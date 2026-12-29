#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 24 14:38:58 2020

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '0.5.4'
__release__ = 20240521
__all__ = ['unit_product', 'unit_division', 'unit_base_power', 'unit_power', 'unit_addition', 'unit_inverse']

import unicodedata
from numbers import Real

from .dictionaries import dictionary, unitless_names, uncertain_names
from .converter import convert, convertible as _convertible
from .helpers.is_number import is_number
from .helpers.unit_string_tools import reduce_units, reduce_parentheses, join_power, power_of_unit, split_power, split_unit
from .helpers.multi_split import multi_split


_superscripts_ = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹⁻', '0123456789-')


def convertible(unit_string1: str, unit_string2: str) -> bool:
    """Return True if both units have the same dimension, density is not used to relate volume and mass."""
    return _convertible(unit_string1, unit_string2, use_density=False)


def unit_split(unit_string: str) -> str:
    """Split a unit string into its components.  For example, 'm/s^2' would be split into ['m', 's^-2']."""
    us = multi_split(unit_string)
    return us


def unit_base_power(unit_string: str) -> tuple:  # tuple[str, int]
    """Return the base and power of a unit string."""
    u_bas, u_pow = '', ''
    oth = ''
    inv = False
    if '/' in unit_string and len(unit_string.split('/')) == 2 and is_number(unit_string.split('/')[0]):
        inv_pow, u_bas = unit_string.split('/')
        inv = True
    else:
        for c in unit_string:
            if c.isdigit():
                u_pow += oth + c
                oth = ''
            elif c in ['-', '+', '.']:
                oth += c
            else:
                if inv and len(u_pow) > 0:
                    if u_pow[0] == '-':
                        u_pow = u_pow[1:]
                    else:
                        u_pow = '-' + u_pow
                if c in ['/']:
                    inv = not inv
                u_bas += oth + c
                oth = ''
        if inv and len(u_pow) > 0:
            if u_pow[0] == '-':
                u_pow = u_pow[1:]
            else:
                u_pow = '-' + u_pow
        inv = False
    # Normalize Unicode digit characters (e.g. ² ³) to ASCII
    if u_pow and any(ord(c) > 127 for c in u_pow):
        u_pow = ''.join(str(unicodedata.digit(c)) if c.isdigit() else c for c in u_pow)
    u_pow = 1 if u_pow == '' else float(u_pow) if '.' in u_pow else int(u_pow)
    if inv:
        u_pow = u_pow * -1 * (float(inv_pow) if '.' in inv_pow else int(inv_pow))
    return u_bas, u_pow


def unit_base(unit_string: str) -> str:
    """Return the base of a unit string."""
    return unit_base_power(unit_string)[0]


def _is_single(unit_string: str) -> bool:
    """Return True for units with only one part, like 'm', 'ft3' or 'day-1', and False for the likes of 'm/s' or '1/s2'."""
    return not any(c in unit_string for c in '*/^+()')


def _unit_parts(unit_string: str):
    """
    Split a unit into a list of [name, power], with negative powers for the parts that are dividing:
    'kg*m/s2' is [['kg', 1], ['m', 1], ['s', -2]].
    Returns None for the units that can't be split this way, like the ones with additions.
    """
    if '(' in unit_string and unit_string.count('(') == unit_string.count(')') \
            and not any(c in unit_string for c in '^+-'):
        unit_string = reduce_parentheses(unit_string)
    if any(c in unit_string for c in '()^+') or '**' in unit_string:
        return None
    parts, sign = [], 1
    for token in map(str.strip, split_unit(unit_string)):
        if token in ('*', '/'):
            sign = -1 if token == '/' else 1
            continue
        if token not in ('1', ''):
            name, power = split_power(token.translate(_superscripts_))
            parts.append([name, sign * power])
        sign = 1
    return parts


def _join_parts(parts: list) -> str:
    """Write the unit made of a list of [name, power], the reverse of _unit_parts."""
    if len(parts) == 0:
        return 'dimensionless'
    if parts[0][1] < 0:
        # start with something in the numerator, if possible
        parts = [part for part in parts if part[1] > 0] + [part for part in parts if part[1] < 0]
    result = '1' if parts[0][1] < 0 else ''
    for name, power in parts:
        result += ('/' if power < 0 else '*' if result else '') + join_power(name, abs(power))
    return result


def _combine(unit_string1: str, unit_string2: str, sign: int):
    """
    Multiply (sign=1) or divide (sign=-1) two units part by part, adding the powers of the parts that are the same
    unit: 'ft3/day' divided by 'ft/day' is 'ft2'. The names from unit_string1 are used, 'day' instead of 'days'.

    Units that need a factor, like 'hours' and 'days', are not combined because the factor would be lost.
    Returns None if any of the units can't be split into parts.
    """
    parts1, parts2 = _unit_parts(unit_string1), _unit_parts(unit_string2)
    if parts1 is None or parts2 is None:
        return None
    result = []
    for name, power in parts1 + [[name, sign * power] for name, power in parts2]:
        for part in result:
            size, other = abs(power), abs(part[1])
            if part[0] == name:
                part[1] += power
            elif _is_same_unit(join_power(name, size), join_power(part[0], other)):
                part[1] += other if power > 0 else -other  # like 'cf' and 'ft3'
            elif size != other and _is_same_unit(name, part[0]):
                part[1] += power
            else:
                continue
            if abs(part[1]) < 1e-9:
                result.remove(part)
            break
        else:
            result.append([name, power])
    return _join_parts(result)


def base_factor(unit_string1: str, unit_string2: str):
    """
    Return the factor for a value in unit_string2 to be multiplied or divided by a value in unit_string1, to
    get the result in the units given by unit_product or unit_division: for 'm' and 'ft2' is the factor from
    'ft2' to 'm2'. It is 1 for the units with several parts, because their names are not changed.
    """
    if not (_is_single(unit_string1) and _is_single(unit_string2)):
        return 1
    base1, (base2, power2) = unit_base(unit_string1), unit_base_power(unit_string2)
    if base1 == base2 or not convertible(base2, base1):
        return 1
    return (convert(1, base2, base1) - convert(0, base2, base1)) ** power2


def _is_same_unit(name1: str, name2: str) -> bool:
    """Return True if both names belong to the same unit."""
    if '1' in (name1, name2) or name1 in uncertain_names or name2 in uncertain_names \
            or not convertible(name1, name2):
        return False
    return convert(1, name1, name2) == 1 and convert(0, name1, name2) == 0


def unit_product(unit_string1: str, unit_string2: str) -> str:
    """Return the product of two unit strings."""
    if unit_string1 is None:
        unit_string1 = 'dimensionless'
    if unit_string2 is None:
        unit_string2 = 'dimensionless'

    if type(unit_string1) is str and len(unit_string1.strip(' ()')) == 0:
        unit_string1 = 'dimensionless'
    if type(unit_string2) is str and len(unit_string2.strip(' ()')) == 0:
        unit_string2 = 'dimensionless'

    if type(unit_string1) is str and len(unit_string1.split('/')) == 2 and unit_string1.split('/')[0] == \
            unit_string1.split('/')[1]:
        unit_string1 = 'dimensionless'
    if type(unit_string2) is str and len(unit_string2.split('/')) == 2 and unit_string2.split('/')[0] == \
            unit_string2.split('/')[1]:
        unit_string2 = 'dimensionless'

    if unit_string2.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        return unit_string1
    if unit_string1.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        if unit_string2.lower().strip(' ()') not in unitless_names:  # dictionary['Dimensionless']:
            return unit_string2
        else:
            return unit_string1

    if unit_string1 == unit_string2:
        if '+' not in unit_string1 and '^' not in unit_string1 and ('/' in unit_string1 or '*' in unit_string1):
            return unit_power(unit_string1, 2)
        elif any(s in unit_base_power(unit_string1)[0] for s in '*/+-'):
            return '(' + unit_string1 + ')2'
        else:
            u1bas, u1pow = unit_base_power(unit_string1)
            return join_power(u1bas, u1pow * 2)

    if unit_string1 != unit_string2 and convertible(unit_string1, unit_string2):
        return unit_product(unit_string1, unit_string1)

    if _is_single(unit_string1) and _is_single(unit_string2):
        u1bas, u1pow = unit_base_power(unit_string1)
        u2bas, u2pow = unit_base_power(unit_string2)
        if convertible(u1bas, u2bas):
            u_pow = u1pow + u2pow
            if u_pow == 0:
                return 'dimensionless'
            if '-' in u1bas and u_pow not in (1, -1):
                u1bas = f"({u1bas})"
            return join_power(u1bas, u_pow)

    result = _combine(unit_string1, unit_string2, 1)
    if result is not None:
        return result

    # units with additions or powers that are units
    for c in ['+', '-', '^']:  # '*','/'
        if c in unit_string1:
            unit_string1 = f"({unit_string1})"
            break
    for c in ['+', '-', '^']:  # '*','/'
        if c in unit_string2:
            unit_string2 = f"({unit_string2})"
            break
    return reduce_units(f"{unit_string1}*{unit_string2}", raise_error=False)


def unit_division(unit_string1: str, unit_string2: str) -> str:
    """Return the division of two unit strings."""
    if unit_string1 is None:
        unit_string1 = 'dimensionless'
    if unit_string2 is None:
        unit_string2 = 'dimensionless'

    if type(unit_string1) is str and len(unit_string1.strip(' ()')) == 0:
        unit_string1 = 'dimensionless'
    if type(unit_string2) is str and len(unit_string2.strip(' ()')) == 0:
        unit_string2 = 'dimensionless'

    if type(unit_string1) is str and len(unit_string1.split('/')) == 2 and unit_string1.split('/')[0] == \
            unit_string1.split('/')[1]:
        unit_string1 = 'dimensionless'
    if type(unit_string2) is str and len(unit_string2.split('/')) == 2 and unit_string2.split('/')[0] == \
            unit_string2.split('/')[1]:
        unit_string2 = 'dimensionless'

    if unit_string2.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        return unit_string1
    if unit_string1.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        if unit_string2.lower().strip(' ()') not in unitless_names:  # dictionary['Dimensionless']:
            return unit_inverse(unit_string2)
        else:
            return unit_string1

    if unit_string1 != unit_string2 and convertible(unit_string1, unit_string2):
        return unit_division(unit_string1, unit_string1)

    if _is_single(unit_string1) and _is_single(unit_string2):
        u1bas, u1pow = unit_base_power(unit_string1)
        u2bas, u2pow = unit_base_power(unit_string2)
        if convertible(u1bas, u2bas):
            u_pow = u1pow - u2pow
            if u_pow == 0:
                return 'dimensionless'
            if '-' in u1bas and u_pow not in (1, -1):
                u1bas = f"({u1bas})"
            return join_power(u1bas, u_pow)

    result = _combine(unit_string1, unit_string2, -1)
    if result is not None:
        return result

    # units with additions or powers that are units
    for c in ['+', '-', '^']:  # '*','/'
        if c in unit_string1:
            unit_string1 = f"({unit_string1})"
            break
    for c in ['+', '-', '^']:  # '*','/'
        if c in unit_string2:
            unit_string2 = f"({unit_string2})"
            break
    result = unit_string1 + '/' + (f"({unit_string2})" if '/' in unit_string2 or '*' in unit_string2 else unit_string2)
    if '+' not in result and '^' not in result:
        result = reduce_parentheses(result) if '-' not in result else result
    return reduce_units(result, raise_error=False)


def unit_power(unit_string: str, power: int or str) -> str:
    """Return the power of a unit string."""
    if unit_string is None:
        unit_string = 'dimensionless'
    if power is None:
        power = 1

    if type(unit_string) is str and len(unit_string.strip(' ()')) == 0:
        unit_string = 'dimensionless'
    if type(power) is str and len(power.strip(' ()')) == 0:
        power = 1
    if isinstance(power, Real) and type(power) not in (int, float):
        # like the integers and floats from NumPy
        power = power.item() if hasattr(power, 'item') else float(power)

    if type(power) in (int, float) and power != 0 and ('/' in unit_string or '*' in unit_string) \
            and '+' not in unit_string and '^' not in unit_string:
        unit_string = reduce_parentheses(unit_string)
        if '(' not in unit_string:
            return power_of_unit(unit_string, power)

    u1bas, u1pow = unit_base_power(unit_string)

    if type(power) in (int, float):
        u_pow = u1pow * power
        if u_pow == 0:
            return 'dimensionless'
        elif u_pow == 1:
            return u1bas
        else:
            return join_power(u1bas, u_pow)
    elif type(power) is str:
        u2bas, u2pow = unit_base_power(power)
        u_pow = u1pow * u2pow
        if u_pow == 0:
            return 'dimensionless'
        elif u_pow == 1:
            return f"{u1bas}^{u2bas}"
        else:
            return f"{u1bas}^{u_pow}{u2bas}"
    else:
        raise TypeError('Power must be units string or numeric.')


def unit_addition(unit_string1:str, unit_string2:str) -> str:
    """Return the addition of two unit strings."""
    if unit_string1 is None:
        unit_string1 = 'dimensionless'
    if unit_string2 is None:
        unit_string2 = 'dimensionless'

    if unit_string2.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        return unit_string1
    if unit_string1.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        if unit_string2.lower().strip(' ()') not in unitless_names:  # dictionary['Dimensionless']:
            return unit_string2
        else:
            return unit_string1

    if convertible(unit_string2, unit_string1):
        return unit_string1
    elif convertible(unit_string1, unit_string2):
        return unit_string2
    else:
        return unit_string1 + '+' + unit_string2


def unit_inverse(unit_string: str) -> str:
    """Return the inverse of a unit string."""
    if unit_string is None:
        unit_string = 'dimensionless'

    if type(unit_string) is str and len(unit_string.strip(' ()')) == 0:
        unit_string = 'dimensionless'

    if unit_string.lower().strip(' ()') in unitless_names:  # dictionary['Dimensionless']:
        return unit_string

    if not _is_single(unit_string):
        # invert each part of the unit, 'kg*m/s2' becomes 's2/kg/m'
        parts = _unit_parts(unit_string)
        if parts is not None:
            return _join_parts([[name, -power] for name, power in parts if power < 0][::-1] +
                               [[name, -power] for name, power in parts if power > 0])

    ubas, upow = unit_base_power(unit_string)
    return join_power(ubas, -upow)
