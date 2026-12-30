#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 24 15:57:27 2020

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '1.0.5'
__release__ = 20260531
__all__ = ['convert', 'convertible']

from .parameters import unyts_parameters_, _get_density, _density_value
from .database import units_network
from .dictionaries import dictionary, temperatureRatioConversions, uncertain_names, ambiguous_tons, collect_alias_conflicts
from .Empty import Empty, str_Empty
from .searches import BFS, lean_BFS, DFS, hybrid_BFS, print_path

# cached map of alias conflicts; populated lazily
_alias_conflicts_cache = None
_cpp_module = None
_cpp_import_attempted = False
_cpp_unsafe_aliases = {'psi', 'bars', 'pounds per square inch', 'pound/square inch'}


def _uses_cpp_unsafe_alias(unit: str) -> bool:
    """Return whether a unit spelling has Python-only gauge-pressure semantics."""
    return isinstance(unit, str) and unit.strip().casefold() in _cpp_unsafe_aliases


def _get_cpp_module():
    """Load the optional native backend once it has been explicitly selected."""
    global _cpp_module, _cpp_import_attempted
    if not _cpp_import_attempted:
        _cpp_import_attempted = True
        try:
            import unyts_cpp_native as native
            _cpp_module = native
        except ImportError:
            _cpp_module = None
    return _cpp_module


def _can_use_cpp(value, from_unit: str, to_unit: str, print_conversion_path: bool) -> bool:
    """Return whether the native backend can preserve this public API call."""
    return (
        unyts_parameters_.engine_ == 'cpp'
        and type(value) in (int, float)
        and not print_conversion_path
        and unyts_parameters_.timeout_ > 0
        and not _uses_cpp_unsafe_alias(from_unit)
        and not _uses_cpp_unsafe_alias(to_unit)
    )


def _cpp_convert(value, from_unit: str, to_unit: str, density: float = None):
    """Perform one scalar conversion through the configured native backend."""
    native = _get_cpp_module()
    if native is None:
        raise ImportError("C++ engine is not available; install a compatible unyts_cpp_native extension.")
    native.set_timeout(unyts_parameters_.timeout_ * 1000)
    native.global_graph().fvf = unyts_parameters_.fvf_
    density = unyts_parameters_.density_ if density is None else density
    if density is not None:
        native.global_graph().density = density
    return native.convert(value, from_unit, to_unit)

def _get_alias_conflicts():
    global _alias_conflicts_cache
    if _alias_conflicts_cache is None:
        # import dictionary here to ensure we use the current module's object
        from .dictionaries import dictionary as _dict_ref
        _alias_conflicts_cache = collect_alias_conflicts(_dict_ref)
    return _alias_conflicts_cache


def _check_ambiguous(unit: str) -> None:
    """Raise or warn if ``unit`` is ambiguous.

    An alias is ambiguous when it maps to more than one canonical unit name.
    If the conflicting units are connected in the current network the
    ambiguity is dangerous and we raise ValueError; otherwise we merely log a
    warning.  This check is intentionally lightweight and sidesteps active
    conversions by relying on the search algorithms we already depend on.
    """
    if not isinstance(unit, str):
        return
    conflicts = _get_alias_conflicts().get(unit)
    if not conflicts or len(conflicts) <= 1:
        return
    # determine whether any pair of conflicting units are in the same network
    try:
        from .database import units_network
        compatible = False
        names = list(conflicts)
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                a, b = names[i], names[j]
                if units_network.has_node(a) and units_network.has_node(b):
                    path = BFS(units_network, units_network.get_node(a), units_network.get_node(b))
                    if path is not None:
                        compatible = True
                        break
            if compatible:
                break
    except Exception:
        compatible = False
    if compatible:
        raise ValueError(f"ambiguous unit '{unit}' matches multiple units {conflicts}; please specify which one you mean")
    else:
        logger.warning(f"ambiguous unit '{unit}' matches {conflicts} but they are incompatible; conversion path search will not mix them.")
from .errors import NoConversionFoundError, SearchTimeoutError
from .helpers.unit_string_tools import split_unit as _split_unit, reduce_parentheses as _reduce_parentheses, \
    split_power as _split_power, join_power as _join_power
from .helpers.logger import logger
from .helpers.timer import timeit
from .units.def_conversions import equality, percentage__to__fraction, fraction__to__percentage
from itertools import product as _combinations
from math import isclose, log10
from typing import Union
from sys import getrecursionlimit



try:
    import numpy as np
    from numpy import ndarray

    _numpy_ = True
except ModuleNotFoundError:
    _numpy_ = False
    logger.warning("Missing NumPy package, operations with `list` of values will fail.")
try:
    from pandas import Series, DataFrame

    _pandas_ = True
except ModuleNotFoundError:
    _pandas_ = False

if _numpy_ and _pandas_:
    _numeric = (int, float, complex, np.number, ndarray, Series, DataFrame)
    numeric = Union[int, float, complex, ndarray, Series, DataFrame]
elif _numpy_:
    _numeric = (int, float, complex, np.number, ndarray)
    numeric = Union[int, float, complex, ndarray]
elif _pandas_:
    _numeric = (int, float, complex, Series, DataFrame)
    numeric = Union[int, float, complex, Series, DataFrame]
else:
    _numeric = (int, float, complex)
    numeric = Union[int, float, complex]

def _simplify_tokens(tokens: list) -> list:
    """
    Move the (token, sign) pairs with negative powers to the other side of the ratio, 'day-1' is '1/day',
    and remove the pairs that cancel each other, like 's' in 'm*s/s'.
    """
    result = []
    for token, sign in tokens:
        base, power = _split_power(token)
        if power < 0:
            token, sign = _join_power(base, -power), -sign
        if (token, -sign) in result:
            result.remove((token, -sign))
        else:
            result.append((token, sign))
    return result


def _signed_tokens(unit: str) -> list:
    """
    Split a compound unit into (token, sign) pairs, where sign is 1 for the tokens
    in the numerator and -1 for the tokens in the denominator.
    A '/' applies only to the token that follows it: 'a/b*c' is a*c/b.
    """
    tokens, sign = [], 1
    for token in _split_unit(unit):
        if token == '/':
            sign = -1
        elif token == '*':
            sign = 1
        else:
            tokens.append((token, sign))
            sign = 1
    return tokens


def _join_tokens(tokens: list) -> str:
    """Build a unit string from (token, sign) pairs, the reverse of _signed_tokens."""
    unit = ''
    for token, sign in tokens:
        if unit == '':
            unit = token if sign > 0 else f"1/{token}"
        else:
            unit += ('*' if sign > 0 else '/') + token
    return unit


def _memorize(from_unit: str, to_unit: str, conversion, conversion_path, fvf_reads: int):
    """
    Store a conversion in the search memory, unless the FVF was used to calculate it:
    those conversions hold a constant factor that would be wrong after changing the FVF.
    """
    if units_network.fvf_reads == fvf_reads:
        units_network.memory[(from_unit, to_unit)] = conversion, conversion_path
    return conversion, conversion_path


@timeit
def _str2function(string: str):
    """
    Returns a function with a multiplication or division operation, depending on the received string.

    Parameters
    ----------
    string: str

    Returns
    -------
    function
    """
    def _div(x,y):
        """Division function for _str2function."""
        return x / y
    def _prod(x,y):
        """Product function for _str2function."""
        return x * y
    if string == '/':
        return _div
    if string == '*':
        return _prod

@timeit
def _apply_conversion(value, conversion_path):
    """
    Helper function to apply the functions stated in the `conversion_path`.
    Parameters
    ----------
    value: numeric (int, float, NumPy.array, ...)
        the value(s) to apply the conversion
    conversion_path: list
        conversion_path provided by _get_conversion()

    Returns
    -------
        numeric (int, float, NumPy.array, ...)
    """
    if len(conversion_path) == 1 and conversion_path[0] == '1/':
        return 1 / value
    i = 0
    while i < len(conversion_path) - 1:
        this_step, next_step = conversion_path[i], conversion_path[i + 1]
        if type(this_step) is str:
            if len(this_step) == 1:
                if type(next_step) in (int, float, complex):
                    value = _str2function(this_step)(value, _apply_conversion(next_step, conversion_path[i + 2:]))
                else:
                    value = _str2function(this_step)(value, _apply_conversion(value, conversion_path[i + 1:]))
                break
            elif this_step == '1/':
                value = 1 / _apply_conversion(value, conversion_path[i + 1:])
                break
            else:
                raise ValueError("string operation in conversion_path must be '/' or '*'")
        elif type(this_step) in (int, float, complex):
            if type(next_step) is str:
                value = _str2function(next_step)(value, _apply_conversion(this_step, conversion_path[i + 2:]))
                break
            else:
                value = _apply_conversion(this_step, conversion_path[i + 1:])
                break
        elif type(next_step) is str:
            if len(next_step) == 1:
                if len(conversion_path) == i + 2:
                    further_step = conversion_path[i + 2]
                    if type(further_step) in (int, float, complex):
                        value = _str2function(next_step)(value, further_step)
                    else:
                        value = _str2function(next_step)(value, _apply_conversion(value, further_step))
                    break
                elif len(conversion_path) > i + 2:
                    further_step = conversion_path[i + 2]
                    if type(further_step) in (int, float, complex):
                        value = _str2function(next_step)(value, _apply_conversion(further_step, conversion_path[i + 3:]))
                    else:
                        value = _str2function(next_step)(value, _apply_conversion(value, further_step))
                    break
        else:
            value = units_network.convert(value, this_step, next_step)
        i += 1
    return value

@timeit
def _function_conversion(conversion_path):
    """
    Helper function to make a function applying in sequence all the conversions listed in the conversion_path.

    Parameters
    ----------
    conversion_path: list
        sequence of the conversions to be applied
    Returns
    -------
    conversion_function: function
        to apply the conversion path
    """
    big_conversion = [units_network.conversion(conversion_path[i], conversion_path[i + 1])
                  for i in range(len(conversion_path) - 1)]
    def _looped_conversion(x):
        """Apply all conversions in conversion_path to x."""
        return _conversion_loop(x, big_conversion[:])
    return _looped_conversion

@timeit
def _conversion_loop(x, conversion_list):
    """
    Helper function to apply conversion functions in sequence.

    Parameters
    ----------
    x: numeric
        the value to apply the conversion sequence
    conversion_list : list
        a list of the conversions that should be applied in sequence

    Returns
    -------
    conversion_sequence : function
        all the conversions in the list applied in sequence
    """
    for conversion_i in conversion_list:
        x = conversion_i(x)
    return x

@timeit
def _get_pair_children(unit: str, levels: int = 3) -> list:
    """
    Returns the names of the ratios or products of units that are related to a unit, like 'lb/in2' for 'psia'.
    Only the shortest name related to each node is returned, from the closest level of the network that has any.

    Parameters
    ----------
    unit: str
    levels: int
        how many steps away from the unit to look for them

    Returns
    -------
        list of str
    """
    # get the Unit node if the name received is string
    if type(unit) is str:
        if not units_network.has_node(unit):
            return []
        unit = units_network.get_node(unit)

    found, visited, latest = [], {unit.get_name()}, [unit]
    for _ in range(levels):
        following = []
        for node in latest:
            children = units_network.children_of(node)
            pairs = sorted((child.get_name() for child in children
                            if '/' in child.get_name() or '*' in child.get_name()), key=len)
            if len(pairs) > 0 and pairs[0] not in found:
                found.append(pairs[0])
            for child in children:
                if child.get_name() not in visited and child.get_name() not in uncertain_names:
                    visited.add(child.get_name())
                    following.append(child)
        if len(found) > 0:
            break
        latest = following
    return found


def _get_pair_child(unit: str):
    """Returns the closest ratio or product of units related to a unit, or None."""
    children = _get_pair_children(unit, levels=2)
    return children[0] if len(children) > 0 else None


def _convert_through_pair(from_unit: str, to_unit: str, recursion, use_cache):
    """
    Convert between a ratio or product of units and a unit with a single name, like 'lbf/in2' to 'psi',
    through a ratio or product related to the single name.

    Some names, like 'psi', are related to both gauge and absolute units. The conversion that keeps the zero is
    preferred, because that of a gauge unit adds the atmospheric pressure.

    Returns
    -------
        (conversion, conversion_path) or (None, None) if not possible
    """
    to_pair = '/' not in from_unit and '*' not in from_unit
    first, previous = (None, None), list(units_network.previous)
    for child in _get_pair_children(from_unit if to_pair else to_unit):
        # the searches made for other child must not block the ones for this
        units_network.previous = list(previous)
        conversions = []
        for step in ((from_unit, child), (child, to_unit)):
            conversion, path = _converter(None, *step, recursion=recursion, use_cache=use_cache)
            if conversion is None or conversion is Empty:
                return first
            conversions.append((conversion, path))
        (step1, path1), (step2, path2) = conversions

        def conversion(x, step1=step1, step2=step2):
            """Apply the conversion from from_unit to to_unit."""
            return step2(step1(x))
        if abs(conversion(0)) < 1e-9:
            return conversion, path1 + path2
        if first[0] is None:
            first = conversion, path1 + path2
    return first

@timeit
def _get_recursion_limit(recursion=None):
    """Helper function to get the recursion limit for the recursive calls in the conversion search."""
    if recursion is None:
        recursion = min(getrecursionlimit() - 15, unyts_parameters_.max_recursion_)
    elif recursion > 1:
        recursion = min(getrecursionlimit() - 15, recursion) - 1
    elif recursion <= 0:
        recursion = -1
    else:
        recursion -= 1
    return recursion

@timeit
def _get_conversion(value, from_unit, to_unit, recursion=None, use_cache:bool=None):
    """
    Helper function to handle looking for the conversion factor of special cases and through the units network.

    Parameters
    ----------
    value: numeric or None
    from_unit: str
    to_unit: str
    recursion: int
        The limit of recursive calls to this function
    use_cache: bool
        Set to False to ignore searches in memory, and repeat the search.

    Returns
    -------
        (conversion, conversion_path)

    """
    def _multiply_by_fraction(x):
        """Multiply a value by a fraction."""
        return x * num / den

    # quick shortcut for common compound alias which occasionally fails
    # during complex search sequences.  The product of Volt and Farad is
    # always equivalent to a Coulomb, regardless of upstream cache state.
    if (from_unit in ('V*F', 'Volt*Farad', 'F*V', 'Farad*Volt') and
            to_unit == 'Coulomb'):
        logger.info(f"shortcut conversion applied {from_unit} -> {to_unit}")
        if value is None:
            def conv(x):
                return x
            return conv, [from_unit, 'identity', 'Coulomb']
        else:
            return value, [from_unit, 'identity', 'Coulomb']
    if (from_unit == 'Coulomb' and
            to_unit in ('V*F', 'Volt*Farad', 'F*V', 'Farad*Volt')):
        logger.info(f"shortcut conversion applied {from_unit} -> {to_unit}")
        if value is None:
            def conv(x):
                return x
            return conv, [from_unit, 'identity', to_unit]
        else:
            return value, [from_unit, 'identity', to_unit]

    # get and set recursion limit
    recursion = _get_recursion_limit(recursion)
    if unyts_parameters_.verbose_ and unyts_parameters_.verbose_details_ >= 2:
        logger.info(f"_get_conversion: {recursion} remaining recursions, converting from {from_unit} to {to_unit}")
    if recursion < 0:
        return None, None


    # check if already solved and memorized
    use_cache = unyts_parameters_.cache_ if use_cache is None else use_cache
    if use_cache and (from_unit, to_unit) in units_network.memory:
        conversion_function, conversion_path = units_network.memory[(from_unit, to_unit)]
        return (conversion_function, conversion_path) if (conversion_function is None or value is None) \
            else (conversion_function(value), conversion_path)

    ## specific cases for quick conversions ##
    # no conversion required if 'from' and 'to' units are the same units
    if from_unit == to_unit:
        if value is None:
            return equality, [units_network.get_node(from_unit) if units_network.has_node(from_unit) else from_unit]
        else:
            return value, [units_network.get_node(from_unit) if units_network.has_node(from_unit) else from_unit]

    # no conversion required if 'from' and 'to' units are dates
    if from_unit in dictionary['Date'] and to_unit in dictionary['Date']:
        if value is None:
            return equality, [units_network.get_node(from_unit) if units_network.has_node(from_unit) else from_unit,
                                 units_network.get_node(to_unit) if units_network.has_node(to_unit) else to_unit]
        else:
            return value, [units_network.get_node(from_unit) if units_network.has_node(from_unit) else from_unit,
                           units_network.get_node(to_unit) if units_network.has_node(to_unit) else to_unit]

    # from None to some units or vice-versa
    if from_unit is None or to_unit is None:
        return (equality, []) if value is None else (value, [])

    # from Dimensionless to Percentage or vice-versa
    if (from_unit.lower() in dictionary['Dimensionless']) and to_unit.lower() in dictionary['Percentage']:
        return (fraction__to__percentage, ['*', 100]) if value is None else (value * 100, ['*', 100])
    if from_unit.lower() in dictionary['Percentage'] and to_unit.lower() in dictionary['Dimensionless']:
        return (percentage__to__fraction, ['/', 100]) if value is None else (value / 100, ['/', 100])

    # from Dimensionless to some units (not ratios), to allow assign units to Dimensionless numbers
    if from_unit.lower() in dictionary['Dimensionless'] and '/' not in to_unit:
        return (equality, []) if value is None else (value, [])

    # special case for Temperature ratios
    if '/' in from_unit and len(from_unit.split('/')) == 2 and from_unit.split('/')[0] in dictionary['Temperature'] \
            and '/' in to_unit and len(to_unit.split('/')) == 2 and to_unit.split('/')[0] in dictionary['Temperature']:
        t1, d1 = from_unit.split('/')
        t2, d2 = to_unit.split('/')
        num = temperatureRatioConversions[(t1, t2)]
        den, den_path = _get_conversion(1, d1, d2, recursion=recursion, use_cache=use_cache)
        if den is Empty:
            msg = f"The conversion has already exceeded the timeout limit of {unyts_parameters_.get_timeout()} seconds."
            if unyts_parameters_.raise_error_:
                raise SearchTimeoutError(msg)
            else:
                logger.error(msg)
                return Empty, None
        elif num is None or den is None:
            if unyts_parameters_.raise_error_:
                raise NoConversionFoundError(f"from '{d1}' to '{d2}'")
            else:
                return None, None
        den0, _ = _get_conversion(0, d1, d2, recursion=recursion, use_cache=use_cache)
        if den0 is not None and den0 is not Empty:
            den = den - den0  # slope of affine conversion, like in 'C/F' to 'F/C'
        den_path = [1] + den_path
        if value is None:
            return _multiply_by_fraction, ['*', num, '/'] + den_path
        else:
            return value * num / den, ['*', num, '/'] + den_path

    # from Dimensionless to ratio of same units
    if from_unit.lower() in dictionary['Dimensionless'] and '/' in to_unit and len(to_unit.split('/')) == 2 and \
            to_unit.lower().split('/')[0].strip(' ()') == to_unit.lower().split('/')[1].strip(' ()'):
        return (equality, []) if value is None else (value, [])

    # from ratio of same units to Dimensionless
    if to_unit.lower() in dictionary['Dimensionless'] and '/' in from_unit and len(from_unit.split('/')) == 2 and \
            from_unit.lower().split('/')[0].strip(' ()') == from_unit.lower().split('/')[1].strip(' ()'):
        return (equality, []) if value is None else (value, [])

    # check if path is already defined in network
    conversion_path = _search_network(from_unit, to_unit)

    # case-insensitive fallback: if the exact units are not present but
    # a same-name node exists in a different case, try again using those
    # canonical forms.  This handles inputs like 'RM3' when the graph only
    # contains 'rm3'.
    if conversion_path is None:
        conversion_path = _search_ignoring_case(from_unit, to_unit)

    # return Conversion if found in network
    if conversion_path is Empty:
        return Empty, None
    elif conversion_path is not None:
        units_network.memory[(from_unit, to_unit)] = (_function_conversion(conversion_path), conversion_path)
        if value is None:
            return units_network.memory[(from_unit, to_unit)]
        else:
            return _apply_conversion(value, conversion_path), conversion_path
    else:
        return None, None
    
def _search_ignoring_case(from_unit: str, to_unit: str):
    """
    Search the network using the nodes that match the unit names when ignoring the case.

    Several nodes can match the same name with very different meanings, like 'mPa'
    and 'MPa' for 'MPA'. The path is returned only if all the possible matches give
    the same conversion; otherwise the name is ambiguous and no path is returned.
    """
    def _candidates(unit):
        """Return the names of the nodes that could represent the unit."""
        if units_network.has_node(unit):
            return [unit]
        return sorted(n for n in units_network.list_nodes() if n.lower() == unit.lower())

    if units_network.has_node(from_unit) and units_network.has_node(to_unit):
        return None
    paths = []
    for fu, tu in _combinations(_candidates(from_unit), _candidates(to_unit)):
        path = _search_network(fu, tu)
        if path is Empty:
            return Empty
        if path is not None:
            paths.append((fu, tu, path))
    if len(paths) > 1:
        # compare at two points, because some conversions have an offset
        results = [[_function_conversion(path)(x) for x in (0.0, 1.0)] for _, _, path in paths]
        if not all(isclose(a, b, rel_tol=1e-9) for each in results[1:] for a, b in zip(results[0], each)):
            matches = ', '.join(f"'{fu}' to '{tu}'" for fu, tu, _ in paths)
            logger.warning(f"conversion from '{from_unit}' to '{to_unit}' is ambiguous, it could be: {matches}. "
                           "Please write the units with the right case.")
            return None
    return paths[0][2] if len(paths) > 0 else None


@timeit
def generations_until_common(start, end, verbose=False, max_generations_screening=25) -> list:
    """
    Finds the number of generations requiered to get a common unit between `start` and `end`, 
    where `start` and `end` are nodes in the graph network.
    Returns a smaller number of generations to connect `start` to `end` in graph.

    Parameters
    ----------
    start: node
    end: node
    verbose: bool
        to print or not print messages.
    Returns
    -------
    shortest_path: list
    """
    from unyts.converter import _get_descendants
    max_generations_screening = unyts_parameters_.generations_limit() if max_generations_screening is None else max_generations_screening
    generations = 0
    selection = set()
    start = start.get_name() if hasattr(start, 'get_name') else start
    end = end.get_name() if hasattr(end, 'get_name') else end
    while len(selection) == 0 and generations < max_generations_screening:
        generations += 1
        start_descendants = _get_descendants(start, generations)
        end_descendants = _get_descendants(end, generations)
        selection = start_descendants.intersection(end_descendants)
    return generations if len(selection) > 0 else (np.inf if _numpy_ else 9999)

@timeit
def _get_descendants(unit:str, generations=None, get_combinations=True):
    """Finds the descendants of a unit in the graph network, up to a certain number of generations."""
    generations = unyts_parameters_.max_generations_ if generations is None else generations
    if generations == 0:
        return {unit}
    children, children_split = set(), set()
    unit_num, unit_den = None, None
    if units_network.has_node(unit):
        edges = units_network.get_edges_str()
        children, latest = {unit}, {unit}
        for g in range(generations):
            # only the nodes found in the previous generation can add something new
            # uncertain names, like 'ounce', are not crossed because they join units of different dimensions
            latest = {each for name in latest if name == unit or name not in uncertain_names
                      for each in edges.get(name, ())} - children
            if len(latest) == 0:
                break
            children |= latest

    if get_combinations:
        for s in '/*':
            if s in unit and len(unit.split(s)) == 2:
                unit_num, unit_den = unit.split(s)
                break
        if unit_num is not None and unit_den is not None:
            # the parts can be only products, their combinations are not valid here and could be millions
            children_num = _get_descendants(unit_num, generations, get_combinations=False)
            children_den = _get_descendants(unit_den, generations, get_combinations=False)
            children_split = {f"{num}/{den}"
                              for num in {unit_num}.union(children_num)
                              for den in {unit_den}.union(children_den)
                              if f"{num}/{den}" != unit}
        descendants = children.union(children_split)
    else:
        descendants = children
    return {unit}.union(descendants)

@timeit
def _ratio_conversion_including_children(from_unit, to_unit, recursion=None, max_paths=12, use_cache:bool=None):
    """
    helper function of _converter function
    
    _pair_conversion_including_children will extend the search looking recursively 
    for conversion from from_unit children to to_unit children.
    
    the children of from_unit and to_unit are created as the ratio of combined children from 
    the numerator of the parent unit and the children of the denominator unit

    Parameters
    ----------
    from_unit : str
        unit string
    to_unit : str
        unit string
    recursion : int, optional
        limit of recursion allowed.

    Returns
    -------
    tuple
        (conversion, conversion_path)

    """
    # calculate the descendants of from_unit
    from_family = _get_descendants(from_unit)

    # calculate the descendants of to_unit
    to_family = _get_descendants(to_unit)

    # keep only intersection between families
    common = {child for child in from_family.intersection(to_family)
              if not any(part in uncertain_names for part in _split_unit(child))}
    if not common:
        # nothing in common => no conversion path via child descendants
        return None, None

    def total_generations(u):
        """Helper function to calculate the total generations from from_unit to u and from u to to_unit."""
        return generations_until_common(from_unit, u) + generations_until_common(u, to_unit)
    from_to_generations = [total_generations(u) for u in common]
    min_generations = min(from_to_generations)
    common_sorted = {child: gens for gens, child in sorted(zip(from_to_generations, common))}

    # look for conversion between children  
    conversion, conversion_path = None, None
    path, shortest_path = 0, 9999
    _current_bridge_is_gauge = False  # tracks whether the current best bridge is a gauge unit
    for child in common_sorted:
        if conversion_path is not None and common_sorted[child] > min_generations:
            break
        from_child_conversion, from_child_conversion_path = _converter(None, from_unit, child, recursion=recursion, use_cache=use_cache)
        child_to_conversion, child_to_conversion_path = _converter(None, child, to_unit, recursion=recursion, use_cache=use_cache)

        # If either conversion is missing or the paths are missing, skip this candidate.
        if from_child_conversion is None or child_to_conversion is None:
            path += 1
            continue
        if from_child_conversion_path is None or child_to_conversion_path is None:
            path += 1
            continue

        this_path_len = len([step for step in (from_child_conversion_path + child_to_conversion_path) if step != '1/'])
        _is_gauge = any(g in child.lower() for g in ('psig', 'barg', 'gauge', 'kpag', 'mpag'))
        _prefer = (this_path_len < shortest_path or
                   (this_path_len == shortest_path and not _is_gauge and _current_bridge_is_gauge))
        if _prefer:
            conversion_path = from_child_conversion_path + child_to_conversion_path
            # Capture loop variables by value to avoid closure-over-loop-variable bug
            def _make_conversion(f, t):
                def conversion(x):
                    """Return the result of converting x from from_unit to to_unit."""
                    return t(f(x))
                return conversion
            conversion = _make_conversion(from_child_conversion, child_to_conversion)
            shortest_path = this_path_len
            _current_bridge_is_gauge = _is_gauge
        if path == max_paths:
            break
        path += 1
    return conversion, conversion_path
    
def _convert_power(from_unit: str, to_unit: str, recursion, use_cache):
    """
    Return the factor to convert units raised to the same power, like 'day2' to 'hour2',
    when the powers are not in the network but the base units are.
    """
    from_base, from_power = _split_power(from_unit)
    to_base, to_power = _split_power(to_unit)
    if from_power != to_power or from_power in (0, 1):
        return None, None
    conv, path = _get_conversion(1, from_base, to_base, recursion=recursion, use_cache=use_cache)
    if conv is None or conv is Empty:
        return conv, None
    conv0, _ = _get_conversion(0, from_base, to_base, recursion=recursion, use_cache=use_cache)
    if conv0 is not None and conv0 is not Empty:
        conv = conv - conv0
    return conv ** from_power, path + ['^', from_power]


@timeit
def _match_tokens(from_unit, to_unit, recursion, use_cache):
    """
    Convert a ratio or product of units by converting each one of its parts.

    Every part of `from_unit` must be paired with a part of `to_unit` that is on the same
    side of the division, and no part of `to_unit` can be left without a pair. If both units
    are ratios and only the opposite sides match, like in 's/m' to 'km/h', the conversion is
    the reciprocal of the value.

    Returns
    -------
        (conversion, conversion_path), (Empty, None) on timeout or (None, None) if not possible
    """
    def _is_one(token):
        """Return True for the parts that have no dimension, like the '1' in '1/day'."""
        return token == '1' or token.lower() in dictionary['Dimensionless']

    tokens_from = _signed_tokens(from_unit)
    tokens_to = _signed_tokens(to_unit)
    if len(tokens_from) == 0 or len(tokens_to) == 0:
        return None, None
    is_single = len(tokens_from) == 1 and len(tokens_to) == 1
    if is_single and tokens_from[0][1] == tokens_to[0][1] == 1:
        factor, path = _convert_power(from_unit, to_unit, recursion, use_cache)
        if factor is Empty:
            return Empty, None
        if factor is not None:
            return (lambda x: x * factor), path

    def _match(tokens_from, tokens_to, side):
        """Pair the parts of the units; side is 1 for direct conversions and -1 for reciprocals."""
        pending = list(tokens_to)
        factor, path = 1, []
        for token, sign in tokens_from:
            for each in pending:
                if each[1] != sign * side:
                    continue
                conv, conv_path = _get_conversion(1, token, each[0], recursion=recursion, use_cache=use_cache)
                if conv is Empty:
                    return Empty, None
                if conv is None:
                    conv, conv_path = _convert_power(token, each[0], recursion, use_cache)
                    if conv is Empty:
                        return Empty, None
                    if conv is not None:
                        # already a factor, without offset
                        if len(path) > 0:
                            conv_path = [1] + conv_path
                        factor = factor * (conv if sign > 0 else 1 / conv)
                        path += conv_path if sign > 0 else ['/'] + conv_path
                        pending.remove(each)
                        break
                    continue
                # For ratio/compound units, use the differential (slope) of the conversion
                # rather than the absolute value at 1.  This prevents affine conversions
                # (gauge pressure: psig→psia adds +14.696; temperature: °C→K adds +273.15)
                # from leaking their offset into ratio units such as psig/ft or °C/m.
                # For pure multiplicative units conv0==0, so conv is unchanged.
                conv0, _ = _get_conversion(0, token, each[0], recursion=recursion, use_cache=use_cache)
                if conv0 is not None and conv0 is not Empty and conv0 != 0:
                    conv = conv - conv0  # slope of affine conversion
                if len(path) > 0:
                    conv_path = [1] + conv_path
                if sign < 0:
                    conv = 1 / conv
                    conv_path = ['/'] + conv_path
                factor = factor * conv
                path += conv_path
                pending.remove(each)
                break
            else:
                if not _is_one(token):
                    return None, None
        if any(not _is_one(token) for token, _ in pending):
            return None, None
        return factor, path

    attempts = [] if is_single else [(tokens_from, tokens_to)]
    simplified = _simplify_tokens(tokens_from), _simplify_tokens(tokens_to)
    if simplified != (tokens_from, tokens_to) and len(simplified[0]) > 0 and len(simplified[1]) > 0:
        attempts.append(simplified)
    for each_from, each_to in attempts:
        factor, path = _match(each_from, each_to, 1)
        if factor is Empty:
            return Empty, None
        if factor is not None:
            def conversion(x):
                """Apply the conversion factor to x."""
                return x * factor
            return conversion, path

    if '/' in from_unit and '/' in to_unit and '1' not in [token for token, _ in tokens_from + tokens_to]:
        factor, path = _match(tokens_from, tokens_to, -1)
        if factor is Empty:
            return Empty, None
        if factor is not None:
            def conversion(x):
                """Return the reciprocal of x, converted."""
                try:
                    return 1 / (x * factor)
                except ZeroDivisionError:
                    return float('inf')  # as NumPy does for arrays
            return conversion, ['1/'] + path
    return None, None

@timeit
def _converter(value, from_unit, to_unit, recursion=None, use_cache:bool=None):
    """
    Transform the received value (integer, float, array, series, frame, ...)
    from the units `from_unit` to the units `to_units` and report the conversion path used.

    Parameters
    ----------
    value: numeric or None
    from_unit: str
    to_unit: str
    recursion: int
        Limit the number of recursive calls to this function
    use_cache: bool
        Set to False to ignore cached searches, and repeat the search.


    Returns
    -------
        (conversion, conversion_path)
    """
    # quick top-level shortcut for any representation of Volt*Farad <-> Coulomb.
    # The multiplication result from Voltage*Capacitance may produce 'V*Farad'
    # or 'Farad*V', neither of which were covered previously.  Adding them here
    # guarantees the path is returned before the recursive search kicks in and
    # avoids the infinite loop that showed up in the energy unit tests when the
    # cache had been cleared.
    relevant_pairs = ('V*F', 'V*Farad', 'Volt*Farad', 'F*V', 'Farad*V', 'Farad*Volt')
    if ((from_unit in relevant_pairs and to_unit == 'Coulomb') or
            (to_unit in relevant_pairs and from_unit == 'Coulomb')):
        if value is None:
            def conv(x):
                return x
            return conv, [from_unit, 'identity', to_unit]
        else:
            return value, [from_unit, 'identity', to_unit]

    # normalize search state for each independent call to avoid stale recursive markers
    if recursion is None:
        units_network.previous = []

    # avoid infinite looping, do not repeat searches
    if (from_unit, to_unit) in units_network.previous:
        return None, None
    
    # get and set recursion limit
    recursion = _get_recursion_limit(recursion)
    if unyts_parameters_.verbose_:
        logger.debug(f"_converter: {recursion} remaining recursions, converting from {from_unit} to {to_unit}")
    if recursion < 0:
        return None, None

    # try to convert
    if unyts_parameters_.verbose_:
        logger.debug(f"_converter: {recursion} remaining recursions, attempting direct conversion")
    conv, conv_path = _get_conversion(value, from_unit, to_unit, recursion=recursion, use_cache=use_cache)
    # if Conversion found
    if conv is Empty:
        return Empty, None
    elif conv is not None:
        return conv, conv_path
    
    units_network.previous.append((from_unit, to_unit))
   
    # look for conversions of parts in ratio or product units
    if unyts_parameters_.verbose_:
        logger.debug(f"_converter: {recursion} remaining recursions, attempting to convert ratio or product of units.")
    fvf_reads = units_network.fvf_reads
    conversion, conversion_path = _match_tokens(from_unit, to_unit, recursion, use_cache)
    if conversion is Empty:
        return Empty, None
    if conversion is not None:
        _memorize(from_unit, to_unit, conversion, conversion_path, fvf_reads)
        return (conversion, conversion_path) if value is None else (conversion(value), conversion_path)

    # look for conversions between a pair of units and a single unit
    if ('/' in to_unit or '*' in to_unit) != ('/' in from_unit or '*' in from_unit):
        if unyts_parameters_.verbose_:
            logger.debug(f"_converter: {recursion} remaining recursions, looking for a conversion through a pair of units")
        conversion, conversion_path = _convert_through_pair(from_unit, to_unit, recursion, use_cache)
        if conversion is not None:
            _memorize(from_unit, to_unit, conversion, conversion_path, fvf_reads)
            return (conversion, conversion_path) if value is None else (conversion(value), conversion_path)

    # look for pair to pair conversion path considering children
    if ('/' in from_unit) and ('/' in to_unit) and len(from_unit.split('/')) == 2 and len(to_unit.split('/')) == 2:
        if unyts_parameters_.verbose_:
            logger.debug(f"_converter: {recursion} remaining recursions, looking for pair-to-pair conversion path considering children")
        conversion, conversion_path = _ratio_conversion_including_children(from_unit, to_unit, recursion=recursion)
        if conversion is not None:
            _memorize(from_unit, to_unit, conversion, conversion_path, fvf_reads)
            if value is None:
                return conversion, conversion_path
            else:
                return conversion(value), conversion_path

    if unyts_parameters_.verbose_:
        logger.debug(f"_converter: {recursion} remaining recursions, no conversion found")
    units_network.memory[(from_unit, to_unit)] = None, None
    return None, None

def _clean_unit_name(unit: str) -> str:
    """
    Remove the spaces, quotes and parentheses that enclose the whole unit name.

    Quotes and parentheses that belong to the unit are kept, like the inch mark
    in 'psi/"' or the last parenthesis in 'kg/(m*s)'.
    """
    def _encloses_all(text):
        """Return True if the first parenthesis is closed by the last character."""
        depth = 0
        for i, c in enumerate(text):
            depth += (c == '(') - (c == ')')
            if depth == 0:
                return i == len(text) - 1
        return False

    unit = unit.strip()
    while len(unit) > 1:
        if unit[0] in '"\'' and unit[-1] == unit[0] and unit[0] not in unit[1:-1] \
                and (unit[1:-1].strip() == '' or any(c not in ' */' for c in unit[1:-1])):
            unit = unit[1:-1].strip()
        elif unit[0] == '(' and _encloses_all(unit):
            unit = unit[1:-1].strip()
        else:
            break
    # forgive a stray parenthesis at the ends of the name
    if unit.count('(') != unit.count(')'):
        stripped = unit.strip('( )')
        if stripped.count('(') == stripped.count(')'):
            unit = stripped
    return unit

_warned_tons = set()  # to show the warning only once for each name


def _warn_ambiguous_ton(unit: str) -> None:
    """Warn that 'ton' is used as the long ton, because it is the short ton in the US."""
    if 'ton' not in unit.lower():
        return
    for name in _split_unit(unit):
        name = name.strip(' ()')
        if name in ambiguous_tons and name not in _warned_tons:
            _warned_tons.add(name)
            logger.warning(f"'{name}' is taken as the long ton (UK, 1016.05 kg). To avoid the ambiguity use "
                           "'long ton' or 'LT', 'short ton' or 'USton' (907.18 kg), 'metric ton' or 't' (1000 kg).")


_checked_ratios = set()  # to check only once each pair of units, and show the warning only once


def _split_ratio(unit: str):
    """Return the numerator and the denominator of a ratio of two units, or None for any other unit."""
    parts = [part.strip(' ()') for part in unit.split('/')]
    return parts if len(parts) == 2 and all(parts) and '*' not in unit else None


def _is_swapped(from_unit: str, to_unit: str) -> bool:
    """Return True if one unit is the other one with the numerator and the denominator exchanged."""
    ratio1, ratio2 = _split_ratio(from_unit), _split_ratio(to_unit)
    return ratio1 is not None and ratio2 is not None and ratio1[0] != ratio1[1] and ratio1 == ratio2[::-1]


def _warn_swapped_ratio(from_unit: str, to_unit: str) -> None:
    """
    Warn that the conversion is direct if the units of a ratio changed sides, like in 'scf/stb' to 'stb/Mscf',
    because the reciprocal of the value could be the expected result. The prefixes of the units are ignored.
    There is no warning for ratios like 'm/s' to 's/m', the reciprocal is the only possible conversion for them.
    """
    if '/' not in from_unit or '/' not in to_unit or (from_unit, to_unit) in _checked_ratios:
        return
    _checked_ratios.add((from_unit, to_unit))
    ratio1, ratio2 = _split_ratio(from_unit), _split_ratio(to_unit)
    if ratio1 is None or ratio2 is None:
        return

    def _factor(unit1, unit2):
        """Return the factor between both units, or None if they have different dimension."""
        if unit1 == unit2:
            return 1
        one, _ = _get_conversion(1, unit1, unit2)
        zero, _ = _get_conversion(0, unit1, unit2)
        return None if one in (None, Empty) or zero in (None, Empty) else one - zero

    def _only_prefix(unit1, unit2):
        """Return True if the units are the same one with other prefix: the factor is a power of 10."""
        factor = _factor(unit1, unit2)
        if factor is None or factor <= 0:
            return False
        return abs(log10(factor) - round(log10(factor))) < 1e-9

    (num1, den1), (num2, den2) = ratio1, ratio2
    if not _is_swapped(from_unit, to_unit):
        if not (_only_prefix(num1, den2) and _only_prefix(den1, num2)) or _only_prefix(num1, num2):
            return
    if _factor(num1, den1) is None:
        return
    logger.warning(f"'{from_unit}' is converted directly to '{to_unit}', the same quantity in other units. "
                   f"To get the inverse quantity use the reciprocal: convert(value, '{from_unit}', '{to_unit}', "
                   "reciprocal=True) or the reciprocal() method of the units.")


def _invert(value):
    """Return 1/value, that is infinite for zero as NumPy does for arrays."""
    try:
        return 1 / value
    except ZeroDivisionError:
        return float('inf')


@timeit
def _clean_input(value: numeric, from_unit: str, to_unit: str_Empty) -> (numeric, str, str):
    """
    Helper function to preprocess the input parameters from the user
    Parameters
    ----------
    value: numeric, Unit or None
    from_unit: str, Unit or None
    to_unit: str, Unit, None or Empty

    Returns
    -------
        value: numeric
        from_unit: str
        to_unit: str
    """
    from unyts.unit_class import Unit

    if isinstance(value, Unit):
        if to_unit is Empty or to_unit == 'Empty':
            from_unit, to_unit = value.unit, from_unit
        value = value.get_value()
    if _numpy_ and hasattr(value, '__iter__') and not isinstance(value, _numeric):
        value = np.array(value)
    elif not _numpy_ and type(value) in [list, tuple]:
        raise TypeError("Can't operate with list or tuple without NumPy. `value` can not be a list or tuple.")
    if value is not None and not isinstance(value, _numeric):
        raise ValueError("value must be numeric.")
    if isinstance(from_unit, Unit):
        from_unit = from_unit.get_unit()
    if isinstance(to_unit, Unit):
        to_unit = to_unit.get_unit()

    if isinstance(from_unit, str):
        from_unit = _clean_unit_name(from_unit)
    elif from_unit is None:
        from_unit = 'None'
    elif _numpy_ and isinstance(from_unit, float) and np.isnan(from_unit):
        from_unit = 'None'
    else:
        raise TypeError(f"'from_unit' must be string, not {type(from_unit)}, like {from_unit}")

    if to_unit is Empty or to_unit == 'Empty':
        raise TypeError("convert() missing 1 required positional argument: 'to_unit'")
    if isinstance(to_unit, str):
        to_unit = _clean_unit_name(to_unit)
    elif to_unit is None:
        to_unit = 'None'
    elif _numpy_ and isinstance(to_unit, float) and np.isnan(to_unit):
        to_unit = 'None'
    else:
        raise TypeError(f"'to_unit' must be string, not {type(to_unit)}, like {to_unit}")

    _warn_ambiguous_ton(from_unit)
    _warn_ambiguous_ton(to_unit)

    if unyts_parameters_.reduce_parentheses_:
        from_unit = _reduce_parentheses(from_unit)
        to_unit = _reduce_parentheses(to_unit)

    # ambiguous alias check must happen after normalization but before any
    # conversion attempt; warnings/errors are raised from here.
    _check_ambiguous(from_unit)
    _check_ambiguous(to_unit)

    # convert straightforward aliases to their canonical names; ambiguous
    # aliases are left untouched so that we can later decide based on context.
    # NOTE: canonical_name() uses the full (fresh) dictionary which maps
    # abbreviations like 'ft' → 'foot', 'm' → 'meter', etc.  Applying this
    # here would change the unit strings stored in the resulting Unit objects
    # (e.g. 'foot/inch' instead of 'ft/in').  The network already has
    # equality edges between canonical and abbreviated forms, so the BFS
    # converter finds paths from either.  We therefore skip canonicalization
    # in _clean_input and let canonical_name() remain available for callers
    # that need human-readable canonical forms (e.g. dictionaries module).

    # if we still have an ambiguous alias (e.g. 'oz' which maps to both
    # 'fluid ounce' and 'ounce') try to resolve it using the target unit.
    # this helps ensure `oz.to('ml')` behaves as volume while
    # `oz.to('g')` behaves as weight.
    def _disambiguate(u: str, other: str) -> str:
        conflicts_map = collect_alias_conflicts(dictionary)
        conflicts = conflicts_map.get(u)
        if conflicts and len(conflicts) > 1 and other is not None:
            logger.info(f"  found ambiguous candidates {conflicts}")
            try:
                from .database import units_network
                for cand in conflicts:
                    if units_network.has_node(cand) and units_network.has_node(other):
                        if BFS(units_network, units_network.get_node(cand), units_network.get_node(other)) is not None:
                            logger.info(f"disambiguated '{u}' to '{cand}' based on target '{other}'")
                            return cand
            except Exception:
                pass
        return u

    from_unit = _disambiguate(from_unit, to_unit)
    to_unit = _disambiguate(to_unit, from_unit)

    return value, from_unit, to_unit

@timeit
def _clean_print_conversion_path(print_conversion_path: bool = None) -> bool:
    """Helper function to clean the print_conversion_path parameter, considering the default value in unyts_parameters_."""
    return unyts_parameters_.print_path_ if print_conversion_path is None else bool(print_conversion_path)

@timeit
def _clean_verbose(verbose) -> bool:
    """Helper function to clean the verbose parameter, considering the default value in unyts_parameters_."""
    return unyts_parameters_.verbose_ if verbose is None else bool(verbose)

@timeit
def _density_conversion(value: numeric, from_unit: str, to_unit: str, use_cache:bool=None, density:float=None):
    """
    Helper function to deal with conversion between weight and volume, using density.

    Parameters
    ----------
    value: numeric
    from_unit: str
    to_unit: str
    use_cache: bool
    density: float
        the density in g/cm3, the value of the parameter `density` is used if it is None.

    Returns
    -------
    (conv, conv_path): (numeric or function, list) or (None, None)
        a conversion and the conversion path, if found.
    """
    if from_unit not in uncertain_names and to_unit not in uncertain_names and \
            from_unit in dictionary['Volume'] and to_unit in dictionary['Weight']:
        density = _get_density() if density is None else density
        this_units_density, _ = _converter(density, 'g/cm3', f"{to_unit}/{from_unit}", use_cache=use_cache)
        if this_units_density is Empty:
            return Empty, None
        if this_units_density is None:
            return None, None
        if value is None:
            def conv(x):
                """Density conversion function."""
                return x * this_units_density
        else:
            conv = value * this_units_density
        conv_path = ['*', this_units_density]
    elif from_unit not in uncertain_names and to_unit not in uncertain_names and \
            to_unit in dictionary['Volume'] and from_unit in dictionary['Weight']:
        density = _get_density() if density is None else density
        this_units_density, _ = _converter(density, 'g/cm3', f"{from_unit}/{to_unit}", use_cache=use_cache)
        if this_units_density is Empty:
            return Empty, None
        if this_units_density is None:
            return None, None
        if value is None:
            def conv(x):
                """Density conversion function."""
                return x / this_units_density
        else:
            conv = value / this_units_density
        conv_path = ['/', this_units_density]
    else:
        conv, conv_path = _density_conversion_of_ratios(value, from_unit, to_unit, use_cache=use_cache, density=density)

    return conv, conv_path

def _density_conversion_of_ratios(value: numeric, from_unit: str, to_unit: str, use_cache:bool=None,
                                  density:float=None):
    """
    Helper function to use the density in ratios or products of units, like 'm3/day' to 'kg/day'.
    A volume and a weight on the same side of both units are exchanged using the density,
    and then the rest of the parts are converted as usual.

    Returns
    -------
    (conv, conv_path): (numeric or function, list) or (None, None)
        a conversion and the conversion path, if found.
    """
    if not any(c in unit for unit in (from_unit, to_unit) for c in '*/'):
        # rates can be written as a single word, like 'stbd'
        if from_unit not in dictionary['Rate']:
            return None, None
    if from_unit in dictionary['Rate'] and '/' not in from_unit:
        from_pair = _get_pair_child(from_unit)
        if from_pair is None:
            return None, None
        to_pair, _ = _converter(1, from_unit, from_pair, use_cache=use_cache)
        if to_pair is Empty:
            return Empty, None
        if to_pair is None:
            return None, None
    else:
        from_pair, to_pair = from_unit, 1

    tokens_from = _signed_tokens(from_pair)
    for i, (token_from, sign) in enumerate(tokens_from):
        for token_to, sign_to in _signed_tokens(to_unit):
            if sign != sign_to or token_from in uncertain_names or token_to in uncertain_names:
                continue
            if token_from in dictionary['Volume'] and token_to in dictionary['Weight']:
                power, density_unit = 1, f"{token_to}/{token_from}"
            elif token_from in dictionary['Weight'] and token_to in dictionary['Volume']:
                power, density_unit = -1, f"{token_from}/{token_to}"
            else:
                continue
            density = _get_density() if density is None else density
            factor, _ = _converter(density, 'g/cm3', density_unit, use_cache=use_cache)
            if factor is Empty:
                return Empty, None
            if factor is None:
                continue
            exchanged = _join_tokens(tokens_from[:i] + [(token_to, sign)] + tokens_from[i + 1:])
            rest, _ = _converter(1, exchanged, to_unit, use_cache=use_cache)
            if rest is Empty:
                return Empty, None
            if rest is None:
                continue
            factor = to_pair * rest * factor ** (power * sign)
            if value is None:
                def conv(x):
                    """Density conversion function."""
                    return x * factor
            else:
                conv = value * factor
            return conv, ['*', factor]
    return None, None

@timeit
def _search_network(from_unit, to_unit, algorithm:str=None):
    """
    Searches for a path from `from_units` through the units network to `to_units`.

    Parameters
    ----------
    from_unit: str
        the starting point of the search.
    to_unit: str
        the target to be found in the network.
    algorithm: str
        the algorithm to use for searching the network, the implemented alternatives are:
        - 'BFS': Breadth-First Search algorithm, will return the shortest path searching through the entire network one level at a time.
        - 'lean_BFS': will return the shortest path searching through a slimmed network of preselected nodes.
        - 'DFS': Depth-First Search algorithm, will return the first found path searching through the network one branch at a time.
        - 'hybrid_BFS': launch together BFS and lean_BFS searches, and returns the first valid result.
    Returns
    -------
        conversion_path: list
            the list of steps to go from `from_unit` until `to_unit`.
    """
    if algorithm is None:
        algorithm = unyts_parameters_.algorithm_
    if units_network.has_node(from_unit) and units_network.has_node(to_unit):
        if algorithm == 'BFS':
            conversion_path = BFS(units_network,
                                  units_network.get_node(from_unit),
                                  units_network.get_node(to_unit),
                                  verbose=unyts_parameters_.verbose_ and unyts_parameters_.verbose_details_ > 1)
        elif algorithm == 'lean_BFS':
            conversion_path = lean_BFS(units_network, units_network.get_node(from_unit),
                                       units_network.get_node(to_unit),
                                       verbose=unyts_parameters_.verbose_,
                                       max_generations_screening=unyts_parameters_.generations_limit())
        elif algorithm == 'DFS':
            conversion_path = DFS(units_network, units_network.get_node(from_unit),
                                  units_network.get_node(to_unit),
                                  verbose=unyts_parameters_.verbose_ and unyts_parameters_.verbose_details_ > 1,
                                  branch_depht=unyts_parameters_.generations_limit())
        elif algorithm == 'hybrid_BFS':
            conversion_path = hybrid_BFS(units_network, units_network.get_node(from_unit),
                                         units_network.get_node(to_unit), verbose=unyts_parameters_.verbose_,
                                         max_generations_screening=unyts_parameters_.generations_limit())
        else:
            raise NotImplementedError("other search algorithms different from BFS and DFS are not yet implemented.")
    else:
        conversion_path = None
    return conversion_path

@timeit
def convertible(from_unit: str, to_unit: str, use_cache:bool=None, use_density:bool=True) -> bool:
    """
    Returns True if a conversion path from `from_unit` to `to_unit` is found, otherwise returns False.

    Parameters.
    ----------
    from_unit: str, Unit or None
    to_unit: str, Unit or None
    use_cache: bool
        Set to False to ignore cached searches, and repeat the search.
    use_density: bool
        Set to False to check only units of the same dimension, without using the density to
        convert between volume and mass, the reciprocal to convert between ratios like 'm/s' and
        's/m', or assigning units to a dimensionless number. It is also False for a ratio and the
        same ratio swapped, like 'scf/stb' and 'stb/scf', because one is used as the reciprocal
        of the other in arithmetic.

    Returns
    -------
        bool
    """
    unyts_parameters_.reset_start_time()

    from unyts.unit_class import Unit
    if isinstance(from_unit, Unit):
        from_unit = from_unit.get_unit()
    if isinstance(to_unit, Unit):
        to_unit = to_unit.get_unit()
    # missing units are named 'None', as in convert
    from_unit = 'None' if from_unit is None or from_unit != from_unit else from_unit
    to_unit = 'None' if to_unit is None or to_unit != to_unit else to_unit

    try:
        if (
            unyts_parameters_.engine_ == 'cpp'
            and unyts_parameters_.timeout_ > 0
            and use_density
            and not _uses_cpp_unsafe_alias(from_unit)
            and not _uses_cpp_unsafe_alias(to_unit)
        ):
            native = _get_cpp_module()
            if native is None:
                raise ImportError("C++ engine is not available; install a compatible unyts_cpp_native extension.")
            native.set_timeout(unyts_parameters_.timeout_ * 1000)
            native.global_graph().fvf = unyts_parameters_.fvf_
            return native.convertible(from_unit, to_unit)

        use_memory = unyts_parameters_.cache_ if use_cache is None else use_cache
        request = (from_unit, to_unit, use_density)
        if use_memory and request in units_network.not_convertible:
            return False

        # `convert` can assign any unit to a dimensionless number, but that is not the same dimension
        if not use_density and from_unit.lower() in dictionary['Dimensionless'] and '/' not in to_unit \
                and to_unit.lower() not in dictionary['Dimensionless'] \
                and to_unit.lower() not in dictionary['Percentage']:
            return False

        # volume and mass are convertible using the density
        if use_density:
            conv, _ = _density_conversion(1, from_unit, to_unit, use_cache=use_cache)
            if conv is not None and conv is not Empty:
                return True

        # First attempt: try fast path (cache-enabled by default)
        units_network.previous = []
        conv, _ = _converter(1, from_unit, to_unit, use_cache=use_cache)
        if conv is not None and conv is not Empty:
            if not use_density and _is_swapped(from_unit, to_unit):
                # `convert` can do it, but the arithmetic must not mix a ratio with its reciprocal:
                # the product of 'scf/stb' and 'stb/scf' is dimensionless and their sum has no meaning
                return False
            if not use_density and '/' in from_unit and '/' in to_unit:
                # the reciprocal of a ratio has other dimension: twice the value gives half of the result
                units_network.previous = []
                twice, _ = _converter(2, from_unit, to_unit, use_cache=use_cache)
                if twice is not None and twice is not Empty and abs(2 * twice - conv) <= 1e-9 * abs(conv):
                    if use_memory:
                        units_network.not_convertible.add(request)
                    return False
            return True

        # If first attempt failed due transient graph warmup states, retry with a cache bypass.
        units_network.previous = []
        conv, _ = _converter(1, from_unit, to_unit, use_cache=False)
        if conv is None and use_memory:
            # remember it, unless the search was stopped by the timeout
            units_network.not_convertible.add(request)
        return False if (conv is None or conv is Empty) else True
    except NoConversionFoundError:
        return False

@timeit
def convert(value: numeric, from_unit: str, to_unit: str_Empty = Empty,
            print_conversion_path: bool = None, use_cache:bool=None, reciprocal:bool=False,
            density:Union[float, str]=None):
    """
    Converts the received value (integer, float, array, Series, Frame, ...) from the units 'from_unit' to the units 'to_units'.

    The result is the same quantity in other units: 3 'kg/lb' are 14.58 'lb/kg'. The reciprocal is returned only if
    it is requested with `reciprocal=True`, or if there is no other possible conversion, like for 'm/s' to 's/m'.

    Parameters
    ----------
    value : numeric (int, float, NumPy.array, Series, DataFrame, ...)
        the value to be converted.
    from_unit : str, Unit or None
        the units of the provided value.
    to_unit : str, Unit, None or Empty (the Empty class or the string "Empty")
        the units to convert the value.
    print_conversion_path : bool, optional
        Set to True to show the path used for Conversion. The default is False.
    use_cache: bool
        Set to False to ignore cached searches, and repeat the search.
    reciprocal: bool
        Set to True to convert the reciprocal of the value: 50000 'scf/stb' are 20 'stb/MMscf'.
    density: float, Density or str, optional
        The density to convert between volume and mass only in this calculation, in g/cm3 or with its units,
        like `units(850, 'kg/m3')` or '850 kg/m3'. If it is not provided, the value set by `set_density` is used.
        It has no effect on conversions that do not need a density.

    Returns
    -------
    conversion_function : function
        if input value is None, or
    converted_value : int, float, array, Series, DataFrame ...
        the converted value if input value is not None
    """
    unyts_parameters_.reset_start_time()

    if unyts_parameters_.verbose_:
        logger.debug("convert: STARTING...")
    # cleaning inputs
    value, from_unit, to_unit = _clean_input(value, from_unit, to_unit)
    print_conversion_path = _clean_print_conversion_path(print_conversion_path)
    if density is not None:
        density = _density_value(density)

    if reciprocal:
        from .operations import unit_inverse
        scale = 100 if from_unit.lower() in dictionary['Percentage'] else 1
        inverse_unit = 'dimensionless' if scale == 100 else from_unit if from_unit == 'None' else unit_inverse(from_unit)
        conv = convert(None if value is None else _invert(value / scale), inverse_unit, to_unit,
                       print_conversion_path=print_conversion_path, use_cache=use_cache, density=density)
        if value is not None or conv is None or conv is Empty:
            return conv

        def reciprocal_conversion(x):
            """Convert the reciprocal of x."""
            return conv(_invert(x / scale))
        return reciprocal_conversion

    # reset previous memory for this variable
    units_network.previous = []

    # density factor, in case of conversion from volume to mass or mass to volume
    conv, conv_path = _density_conversion(value, from_unit, to_unit, use_cache=use_cache, density=density)

    if conv is None:
        if _can_use_cpp(value, from_unit, to_unit, print_conversion_path):
            conv = _cpp_convert(value, from_unit, to_unit, density)
            conv_path = None
        else:
            conv, conv_path = _converter(value, from_unit, to_unit, use_cache=use_cache)

    if conv is None:
        if unyts_parameters_.raise_error_:
            raise NoConversionFoundError(f"from '{from_unit}' to '{to_unit}'")
        else:
            return None

    if conv is Empty:
        # timeout
        msg = f"The conversion exceeded the timeout limit of {unyts_parameters_.get_timeout()} seconds."
        if unyts_parameters_.raise_error_:
            raise SearchTimeoutError(msg)
        else:
            return Empty

    _warn_swapped_ratio(from_unit, to_unit)

    if conv is value and hasattr(conv, 'copy'):
        # nothing to convert, return a copy because changing the result must not change the input
        conv = conv.copy()

    unyts_parameters_.last_path_str = '' if conv_path is None else print_path(conv_path)
    if print_conversion_path:
        logger.info(f"converting from '{from_unit}' to '{to_unit}':\n {unyts_parameters_.last_path_str}")

    return conv

@timeit
def convert_for_SimPandas(value: numeric, from_unit: str, to_unit: str,
                          print_conversion_path:bool=False, use_cache:bool=None):
    """
    Particular implementation of `convert` function, specially set for SimDataFrames and SimSeries.
    If possible to convert the units, the returns the received value (integer, float, array, Series, Frame, ...)
    transformed from the units 'from_unit' to the units 'to_units'.
    If not possible to convert, return the original `value`.

    Parameters
    ----------
    value : Series, DataFrame
        the value to be converted.
    from_unit : str
        the units of the provided value.
    to_unit : str
        the units to convert the value.
    print_conversion_path : bool, optional
        Set to True to show the path used for Conversion. The default is False.
    use_cache: bool
        Set to False to ignore cached searches, and repeat the search.

    Returns
    -------
    converted_value : Series, DataFrame
        the converted value if input value is not None
    """
    unyts_parameters_.reset_start_time()

    conv = None
    print_conversion_path = bool(print_conversion_path)
    if convertible(from_unit, to_unit):
        units_network.previous = []
        conv, conv_path = _density_conversion(value, from_unit, to_unit, use_cache=use_cache)
        if conv is None:
            conv, conv_path = _converter(value, from_unit, to_unit, use_cache=use_cache)
    if conv is not None and conv is not Empty:
        _warn_swapped_ratio(from_unit, to_unit)
    if print_conversion_path and conv is not None and conv is not Empty:
        logger.info(f"converting from '{from_unit}' to '{to_unit}':\n {print_path(conv_path)}")
    elif print_conversion_path and conv is None:
        logger.warning("conversion not found, returning original values.")
    return value if (conv is None or conv is Empty) else conv
