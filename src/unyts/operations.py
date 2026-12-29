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
from .helpers.unit_string_tools import reduce_units, reduce_parentheses, join_power, power_of_unit, split_unit
from .helpers.multi_split import multi_split


_super_numbers_ = dict(zip('⁰¹³²⁴⁵⁶⁷⁸⁹', '0123456789'))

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


def _use_same_names(unit_string1: str, unit_string2: str) -> str:
    """
    Write unit_string2 with the names used in unit_string1 for the same units, like 'day' instead of 'days'.
    Units that need a factor, like 'hours' and 'days', are not changed because the factor would be lost.
    """
    if any(c in unit for unit in (unit_string1, unit_string2) for c in '()+^'):
        return unit_string2
    names = [name.strip() for name in split_unit(unit_string1) if name not in ('*', '/')]
    result = []
    for name in split_unit(unit_string2):
        if name not in ('*', '/') and name.strip() not in names:
            name = next((each for each in names if _is_same_unit(name.strip(), each)), name)
        result.append(name)
    return ''.join(result)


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
        parenthesis = False
        for s in '*/+-':
            if s in unit_base_power(unit_string1)[0]:
                parenthesis = True
                break
        if '+' not in unit_string1 and '^' not in unit_string1 and ('/' in unit_string1 or '*' in unit_string1):
            return unit_power(unit_string1, 2)
        elif parenthesis:
            return '(' + unit_string1 + ')2'
        else:
            u1bas, u1pow = unit_base_power(unit_string1)
            return join_power(u1bas, u1pow * 2)

    if unit_string1 != unit_string2 and convertible(unit_string1, unit_string2):
        return unit_product(unit_string1, unit_string1)

    u1bas, u1pow = unit_base_power(unit_string1)
    u2bas, u2pow = unit_base_power(unit_string2)

    if u1pow == -1 and u2pow != -1:
        return unit_division(unit_string2, u1bas)
    elif u1pow != -1 and u2pow == -1:
        return unit_division(unit_string1, u2bas)

    if convertible(u1bas, u2bas):
        u_pow = u1pow + u2pow
        if u_pow == -1:
            result = u1bas + '-1'
        elif u_pow == 1:
            result = u1bas
        elif u_pow == 0:
            result = f"{u1bas}/{u1bas}"
        else:
            for c in ['+', '-', '^']:  # '*','/'
                if c in u1bas:
                    u1bas = f"({u1bas})"
                    break
            result = join_power(u1bas, u_pow)
    else:
        unit_string2 = _use_same_names(unit_string1, unit_string2)
        for c in ['+', '-', '^']:  # '*','/'
            if c in unit_string1:
                unit_string1 = f"({unit_string1})"
                break
        for c in ['+', '-', '^']:  # '*','/'
            if c in unit_string2:
                unit_string2 = f"({unit_string2})"
                break
        result = f"{unit_string1}*{unit_string2}"
    return reduce_units(result, raise_error=False)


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

    u1bas, u1pow = unit_base_power(unit_string1)
    u2bas, u2pow = unit_base_power(unit_string2)

    if u1pow == -1 and u2pow != -1:
        return unit_inverse(unit_product(u1bas, unit_string2))
    elif u1pow != -1 and u2pow == -1:
        return unit_product(unit_string1, u2bas)

    if convertible(u1bas, u2bas):
        u_pow = u1pow - u2pow
        if u_pow == -1:
            result = u1bas + '-1'
        elif u_pow == 1:
            result = u1bas
        elif u_pow == 0:
            result = f"{u1bas}/{u1bas}"
        else:
            for c in ['+', '-', '^']:  # '*','/'
                if c in u1bas:
                    u1bas = f"({u1bas})"
                    break
            result = join_power(u1bas, u_pow)

    elif ('+' not in unit_string1 and '-' not in unit_string1 and '^' not in unit_string1) and (
            '+' not in unit_string2 and '-' not in unit_string2 and '^' not in unit_string2) and (
            '*' in unit_string1 and unit_base(unit_string2) in map(unit_base, unit_string1.split('*'))):
        result = ''
        for u in unit_string1.split('*'):
            if unit_string2 == u:
                return '*'.join([u for u in unit_string1.split('*') if u != unit_string2])
            elif unit_base(unit_string2) == unit_base(u):
                result = (result + '*' + unit_division(u, unit_string2).strip('*')).strip('*')
            else:
                result = f"{result}*{u}".strip('*')
    else:
        unit_string2 = _use_same_names(unit_string1, unit_string2)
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

    if unit_string.count('(') == unit_string.count(')') and '^' not in unit_string and '**' not in unit_string:
        unit_string = reduce_parentheses(unit_string)
    if '(' not in unit_string and ('*' in unit_string or '/' in unit_string):
        # invert each part of the unit, 'kg*m/s2' becomes 's2/kg/m'
        over, under, sign = [], [], 1
        for token in multi_split(unit_string, sep=('*', '/'), remove=None):
            if token in ('*', '/'):
                sign = -1 if token == '/' else 1
                continue
            if token.strip() != '1':
                (over if sign > 0 else under).append(token.strip())
            sign = 1
        return '/'.join(['*'.join(under[::-1]) or '1'] + over)

    ubas, upow = unit_base_power(unit_string)
    if upow == -1:
        return ubas
    elif upow < -1:
        return f"{ubas}{abs(upow)}"
    elif upow > 1:
        return f"{ubas}{-1 * upow}"
    return ubas + '-1'  # '1/' + ubas
