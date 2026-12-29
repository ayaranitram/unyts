#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 24 15:57:27 2020

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '0.5.2'
__release__ = 20230118
__all__ = ['split_ratio', 'split_product', 'split_unit', 'split_power', 'join_power', 'power_of_unit',
           'reduce_parentheses', 'reduce_units']

from re import split, match, fullmatch
from .multi_split import multi_split


def split_ratio(unit: str) -> list:  # list[str]  not sub-typing in order to be compatible with Python 3.7 - 3.9
    """Splits a unit string by '/' and returns a list of stripped strings."""
    return list(map(str.strip, unit.split('/')))


def split_product(unit: str) -> list:  # list[str]  not sub-typing in order to be compatible with Python 3.7 - 3.9
    """Splits a unit string by '*' and returns a list of stripped strings."""
    return list(map(str.strip, unit.split('*')))


def split_unit(unit: str) -> list:
    """Splits a unit string by '*' and '/' and returns a list of stripped strings."""
    return multi_split(unit,
                       sep=('*', '/',),
                       remove=None)


def split_power(unit: str) -> tuple:
    """Split a single unit into its name and its power: 'day2' -> ('day', 2), 'm0.5' -> ('m', 0.5), 'm' -> ('m', 1)."""
    found = fullmatch(r'(.*[^\d.+-])([+-]?\d+(?:\.\d+)?)', unit.strip())
    if found is None:
        return unit.strip(), 1
    power = float(found.group(2))
    return found.group(1), int(power) if power == int(power) else power


def join_power(base: str, power) -> str:
    """Write a unit raised to a power, the reverse of split_power."""
    # the rounding removes the noise from fractional powers, like 0.1 + 0.2
    power = round(power, 9)
    power = int(power) if power == int(power) else power
    return base if power == 1 else f"{base}{power}"


def power_of_unit(unit: str, power) -> str:
    """Raise every part of a product or ratio of units to a power: 'm/day' to the power of 2 is 'm2/day2'."""
    result, sign = [[], []], 0
    for token in map(str.strip, split_unit(unit)):
        if token in ('*', '/'):
            sign = int(token == '/')
            continue
        if token != '1':
            base, base_power = split_power(token)
            # a negative power moves the unit to the other side of the ratio
            total = base_power * abs(power)
            result[sign if power > 0 else 1 - sign].append(join_power(base, total))
        sign = 0
    return '/'.join(['*'.join(result[0]) or '1'] + result[1])


def reduce_parentheses(unit: str) -> str:
    """Reduces parentheses in a unit string by removing redundant ones."""
    if '(' not in unit and ')' not in unit:
        return unit
    elif unit.count('(') > unit.count(')'):
        raise ValueError("opening parenthesis without closing parenthesis")
    elif unit.count('(') < unit.count(')'):
        raise ValueError("closing parenthesis without opening parenthesis")
    for o in ['^', '**', '+', '-']:
        if o in unit:
            print("not implemented to remove parenthesis when ' + o + ' is in the unit string")
            return unit

    # the power of a parenthesis applies to every unit inside it
    position = unit.find('(')
    while position >= 0:
        depth, end = 0, position
        for end in range(position, len(unit)):
            depth += (unit[end] == '(') - (unit[end] == ')')
            if depth == 0:
                break
        power = match(r'\s*(\d+(?:\.\d+)?)\s*(?=[*/)]|$)', unit[end + 1:])
        if depth == 0 and power is not None:
            inside = power_of_unit(reduce_parentheses(unit[position + 1:end]), float(power.group(1)))
            unit = f"{unit[:position]}({inside}){unit[end + 1 + power.end():]}"
        position = unit.find('(', position + 1)

    # the sign of each open parenthesis: -1 if it is dividing, 1 if it is multiplying
    signs = [1]
    result, operator, previous = '', '*', ''
    for token in filter(None, map(str.strip, split(r'([*/()])', unit))):
        if token == '(':
            signs.append(-signs[-1] if operator == '/' else signs[-1])
            operator = '*'
        elif token == ')':
            if len(signs) == 1:
                raise ValueError("closing parenthesis without opening parenthesis")
            signs.pop()
        elif token in '*/':
            operator = token
        elif previous == ')':
            # something that is not a power after the parenthesis
            return unit
        else:
            sign = -signs[-1] if operator == '/' else signs[-1]
            if result == '':
                result = token if sign > 0 else f"1/{token}"
            else:
                result += ('*' if sign > 0 else '/') + token
            operator = '*'
        previous = token
    return result


def reduce_units(unit: str, raise_error=False) -> str:
    """Reduces a unit string by removing redundant terms."""
    def change(unit_):
        """Helper function to change a unit string by replacing '*' with '/' and vice versa."""
        return ('/' + unit_[1:]) if unit_[0] == '*' else ('*' + unit_[1:])

    if raise_error:
        if unit is None:
            raise ValueError("`unit_string` must be an str.")
        if '+' in unit or '-' in unit:
            raise NotImplementedError("`unit_reduce` for units with addition is not implemented.")
    else:
        if unit is None:
            return None
        if '+' in unit or '-' in unit:
            return unit

    # quick win: simple form X/X should reduce to '1'
    if unit.count('/') == 1:
        left, right = unit.split('/')
        if left == right:
            return 'dimensionless'  # return '1' would be more intuitive but 'dimensionless' is more explicit and less likely to cause confusion with a unit of '1' (e.g. 1 meter)
    if '/' in unit:
        unit_split = multi_split('*' + unit,
                                 sep=('+', '-', '*', '/', '^', '**', '(', ')'),
                                 remove=' ')
        unit_split = [(unit_split[i] + unit_split[i + 1]) for i in range(0, len(unit_split) - 1, 2)]
        i, simplified, ignore = 0, [], []
        while i < len(unit_split):
            if i in ignore:
                pass
            elif change(unit_split[i]) in unit_split[i + 1:]:
                ignore.append(unit_split[i + 1:].index(change(unit_split[i])) + i + 1)
            else:
                simplified.append(unit_split[i])
            i += 1

        if len(simplified) == 0:
            return unit
        result = ''.join(simplified).strip('*')
        if result.startswith('/'):
            result = '1' + result
        return result
    else:
        return unit
