#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 24 14:34:59 2020

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '0.6.7'
__release__ = 20260224
__all__ = ['Unit', 'is_Unit']

from .errors import WrongUnitsError, WrongValueError, NoConversionFoundError
from .operations import unit_product as _unit_product, unit_division as _unit_division, \
    unit_base_power as _unit_base_power, unit_inverse as _unit_inverse, unit_power as _unit_power, base_factor as _base_factor, \
    convertible as _same_dimension
from .helpers.unit_string_tools import reduce_units as _reduce_units, reduce_parentheses as _reduce_parentheses
from .converter import convert as _convert, convertible as _convertible
from .dictionaries import _all_units
from .parameters import unyts_parameters_
from .helpers.logger import logger
from numbers import Number
from typing import Union


try:
    import numpy as np
    from numpy import ndarray, int64, float64, int32, float32
    _numpy_ = True
except ModuleNotFoundError:
    _numpy_ = False
try:
    from pandas import Series, DataFrame
    _pandas_ = True
except ModuleNotFoundError:
    _pandas_ = False

if _numpy_ and _pandas_:
    _number = (int, float, complex, int32, int64, float32, float64)
    number = Union[int, float, complex, int32, int64, float32, float64]
    _numeric = (int, float, complex, int32, int64, float32, float64, ndarray, Series, DataFrame)
    numeric = Union[int, float, complex, int32, int64, float32, float64, ndarray, Series, DataFrame]
    _array_like = (ndarray, Series, DataFrame)
    array_like = Union[ndarray, Series, DataFrame]
elif _numpy_:
    _number = (int, float, complex, int32, int64, float32, float64)
    number = Union[int, float, complex, int32, int64, float32, float64]
    _numeric = (int, float, complex, ndarray, int32, int64, float32, float64)
    numeric = Union[int, float, complex, ndarray, int32, int64, float32, float64]
    _array_like = (ndarray, )
    array_like = Union[ndarray]
elif _pandas_:
    _number = (int, float, complex)
    number = Union[int, float, complex]
    _numeric = (int, float, complex, Series, DataFrame)
    numeric = Union[int, float, complex, Series, DataFrame]
    _array_like = (Series, DataFrame)
    array_like = Union[Series, DataFrame]
else:
    _number = (int, float, complex)
    number = Union[int, float, complex]
    _numeric = (int, float, complex)
    numeric = Union[int, float, complex]
    _array_like = (None, )
    array_like = None


class UnytType(type):
    """A metaclass for the Unit class to allow for class-level attributes and methods related to units, such as a list of all valid unit names."""
    def __repr__(self):
        """Return a string representation of the UnytType, which is the name of the class."""
        return self.__name__


def _is_simpandas(other) -> bool:
    """Return True for the objects from SimPandas, that have their own units."""
    return hasattr(other, 'type') and other.type in ('SimSeries', 'SimDataFrame')


class Unit(object, metaclass=UnytType):
    """
    A class to cope with values associated to units, its arithmetic and logic
    operations and conversions.
    """
    class_units = []
    _all_units_str = _all_units()
    __slots__ = ('__unit', '__value', 'name', 'kind')

    def __init__(self, value: numeric, units=None, name=None):
        """Initialize a Unit object with a value and units."""
        if isinstance(value, Unit):
            if units is None:
                value, units = value.value, value.unit
            else:
                value = value.value
        if units is None:
            units = 'dimensionless'
        elif type(units) is str and units.strip() in Unit._all_units_str:
            units = units.strip()
        elif unyts_parameters_.raise_error_:
            raise WrongUnitsError(f"'{units}' is not a valid units name.")
        elif not unyts_parameters_.raise_error_:
            logger.error(f"'{units}' is not a valid units name.")
        self.name = 'unit' if name is None else name
        self.kind = Unit
        self.__value = self.check_value(value)
        self.__unit = units

    @property
    def unit(self):
        """Return the unit of the current Unit object."""
        return self.__unit

    @unit.setter
    def unit(self, units):
        """Set the unit of the current Unit object."""
        self.__unit = units

    @property
    def units(self):
        """Return the units of the current Unit object."""
        return self.__unit

    @units.setter
    def units(self, units):
        """Set the units of the current Unit object."""
        self.__unit = units

    def get_value(self):
        """Return the value of the current Unit object."""
        return self.value

    @property
    def value(self):
        """Return the value of the current Unit object."""
        return self.__value

    @value.setter
    def value(self, value):
        """Validate and set the value of the current Unit object."""
        self.__value = self.check_value(value)

    @property
    def values(self):
        """Return the values of the current Unit object."""
        return self.__value

    @values.setter
    def values(self, value):
        """Validate and set the values of the current Unit object."""
        self.__value = self.check_value(value)

    def __call__(self) -> numeric:
        """Return the value of the current Unit object."""
        return self.value

    def __repr__(self) -> str:
        """Return a string representation of the current Unit object."""
        return f"{self.value}_{self.unit}"

    def __str__(self) -> str:
        """Return a string representation of the current Unit object."""
        if self.unit is None or len(str(self.unit).strip()) == 0:
            return str(self.value)
        else:
            return f"{self.value}_{self.unit}"

    @property
    def dtype(self):
        """Return the data type of the current Unit object."""
        if hasattr(self.values, 'dtype'):
            return self.values.dtype
        elif _numpy_:
            if type(self.value) is int:
                return np.dtype(int)
            elif type(self.value) is float:
                return np.dtype(float)
            elif type(self.value) is complex:
                return np.dtype(complex)
        else:
            raise NotImplementedError("dtype not implemented without NumPy.")

    def convert(self, new_unit: str):
        """Convert the current Unit object to a new unit."""
        if type(new_unit) is not str and hasattr(new_unit, 'units') and type(new_unit.units) is str:
            new_unit = new_unit.units
        elif type(new_unit) is not str:
            raise TypeError("`new_units` should be string.")
        if not _convertible(self.unit, new_unit):
            from .units.custom import UserUnits
            if self.kind is UserUnits:
                logger.warning("'" + str(new_unit) + "' is not valid units for " + str(type(self)) + ".")
                return self
            else:
                raise WrongUnitsError("'" + str(new_unit) + "' is not valid units for " + str(type(self)) + ".")
        from .units.define import units
        value = _convert(self.__value, self.unit, new_unit)
        if type(self) is Unit or not _same_dimension(self.unit, new_unit):
            # the reciprocal of a ratio, or a conversion using the density, can be of other kind
            return units(value, new_unit)
        try:
            return self.kind(value, new_unit)
        except WrongUnitsError:
            from .units.custom import UserUnits
            result = units(value, new_unit)
            if result.kind is not UserUnits:
                raise  # the units are of other kind, like a volume in 'oz' to 'g'
            # other way to write the units, that is not in the dictionary: 'day-1' instead of '1/day'
            return result

    def to(self, new_unit):
        """Convert the current Unit object to a new unit."""
        return self.convert(new_unit)

    def _same_kind(self, other) -> bool:
        """
        Return True if both objects can be added or compared: they are of the same kind, or one of them has a name
        that is not in the dictionary but has the same dimension, like 'day-1' and '1/day'.
        """
        if self.kind is other.kind:
            return True
        from .units.custom import UserUnits
        from .units.unitless import Dimensionless, Percentage
        kinds = self.kind, other.kind
        return UserUnits in kinds and Dimensionless not in kinds and Percentage not in kinds and \
            _same_dimension(other.unit, self.unit)

    def _rebuild(self, value, unit):
        """Return an object of the same kind for a value expressed as it is stored in `self.value`."""
        return self.kind(value, unit)

    def __neg__(self):
        """Return the negative of the current Unit object."""
        return self.kind(self.value.__neg__(), self.unit)

    def __bool__(self):
        """Return the boolean value of the current Unit object."""
        from .units.custom import UserUnits
        from .units.unitless import Dimensionless, Percentage
        if self.kind in (Dimensionless, Percentage, UserUnits):
            return False
        return True

    def __abs__(self):
        """Return the absolute value of the current Unit object."""
        return self.kind(abs(self.value), self.unit)

    def reciprocal(self):
        """Return the reciprocal of the current Unit object, the same as 1/x: 50000 'scf/stb' are 0.00002 'stb/scf'."""
        return 1 / self

    def __add__(self, other):
        """Return the sum of the current Unit object and another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return other.__radd__(self)  # it takes care of the units
        from .units.unitless import Dimensionless, Percentage
        if isinstance(other, Unit):
            if self._same_kind(other):
                if self.unit == other.unit:
                    return self._rebuild(self.value + other.value, self.unit)
                elif _same_dimension(other.unit, self.unit):
                    return self._rebuild(self.value + _convert(other.value, other.unit, self.unit), self.unit)
                elif _same_dimension(self.unit, other.unit):
                    return self._rebuild(_convert(self.value, self.unit, other.unit) + other.value, other.unit)
                else:
                    raise NoConversionFoundError("from '" + self.unit + "' to '" + other.unit + "'")
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return other.kind(self.value + other.value, other.unit)
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value + other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value + other.value, self.unit)
            else:  # add different units
                return self, other
        elif type(other) is tuple:
            result, flag = [], False
            for each in other:
                if type(each) is type(self):
                    result += [self + each]
                    flag = True
                else:
                    result += [each]
            return tuple(result) if flag else other + (self,)
        elif self.kind is Percentage:
            return self.kind((self.value + other) * 100, self.unit)
        elif isinstance(other, _numeric):
            return self.kind(self.value + other, self.unit)
        else:
            raise NotImplementedError(f"Addition of {type(self)} and {type(other)} not implemented.")

    def __radd__(self, other):
        """Return the sum of another value and the current Unit object, handling unit conversions as necessary."""
        return self.__add__(other)

    def __mul__(self, other):
        """Return the product of the current Unit object and another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return other.__rmul__(self)  # it takes care of the units
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if isinstance(other, Unit):
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return other.kind(self.value * other.value, other.unit)
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value * other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value * other.value, self.unit)
            elif self.unit == other.unit:
                return units(self.value * other.value, _unit_product(self.unit, other.unit))
            elif _same_dimension(other.unit, self.unit):
                return units(self.value * _convert(other.value, other.unit, self.unit),
                             _unit_product(self.unit, other.unit))
            elif _same_dimension(self.unit, other.unit):
                return units(other.value * _convert(self.value, self.unit, other.unit),
                             _unit_product(other.unit, self.unit))
            else:
                factor = _base_factor(self.unit, other.unit)
                return units(self.value * other.value * factor, _unit_product(self.unit, other.unit))
        elif type(other) is tuple:
            result = []
            for each in other:
                result += [self * each]
            return tuple(result)
        elif self.kind is Percentage:
            return self.kind(self.value * other * 100, self.unit)
        elif isinstance(other, _numeric):
            return self.kind(self.value * other, self.unit)
        else:
            raise NotImplementedError(f"Product of {type(self)} and {type(other)} not implemented.")

    def __rmul__(self, other):
        """Return the product of another value and the current Unit object, handling unit conversions as necessary."""
        return self.__mul__(other)

    def __pow__(self, other):
        """Return the power of the current Unit object raised to another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            # SimPandas does not have its own reflected power, the one from Pandas would lose the units
            raise NotImplementedError(f"Power of {type(self)} to {type(other)} not implemented.")
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if isinstance(other, Unit):
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return other.kind(self.value ** other.value, other.unit)
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value ** other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value ** other.value, self.unit)
            elif self.unit == other.unit:
                return units(self.value ** other.value, self.unit + '^' + other.unit)
            elif _same_dimension(other.unit, self.unit):
                return units(self.value ** _convert(other.value, other.unit, self.unit), self.unit + '^' + self.unit)
            elif _same_dimension(_unit_base_power(other.unit)[0], _unit_base_power(self.unit)[0]):
                factor = _convert(1, _unit_base_power(other.unit)[0], _unit_base_power(self.unit)[0]) ** _unit_base_power(other.unit)[1]
                return units(self.value ** (other.value * factor), self.unit + '^' + other.unit)
            else:
                return units(self.value ** other.value, self.unit + '^' + other.unit)
        elif type(other) is tuple:
            result = []
            for each in other:
                result += [self ** each]
            return tuple(result)
        elif isinstance(other, _number) and other == -1:
            return self.reciprocal()
        elif self.kind is Percentage:
            return self.kind((self.value ** other) * 100, self.unit)
        elif self.kind is Dimensionless and isinstance(other, _numeric):
            return self.kind(self.value ** other, self.unit)
        elif isinstance(other, _numeric):
            pow_units = _unit_base_power(self.unit)[1] * other
            if ('/' in self.unit or '*' in self.unit) and other not in (0, 1):
                # the power applies to every part of the unit
                pow_units = _unit_power(self.unit, other)
            elif pow_units == 0:
                pow_units = 'Dimensionless'
            elif pow_units == 1:
                pow_units = self.unit if other == 1 else _unit_base_power(self.unit)[0]
            else:
                pow_units = _unit_base_power(self.unit)[0] + str(pow_units)
            return units(self.value ** other, pow_units)
        else:
            raise NotImplementedError(f"Power of {type(self)} to {type(other)} not implemented.")

    def __rpow__(self, other):
        """Return the power of another value raised to the current Unit object, handling unit conversions as necessary."""
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if self.kind is Percentage:
            return units((other ** self.value), 'Dimensionless')
        elif self.kind is Dimensionless:
            return units(other ** self.value, self.unit)
        else:
            raise TypeError(f"unsupported operand type(s) for ** or pow(): '{type(other)}' and '{type(self)}.")

    def __sub__(self, other):
        """Return the difference of the current Unit object and another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return other.__rsub__(self)  # it takes care of the units
        # return self.__add__(other * -1)
        from .units.unitless import Dimensionless, Percentage
        if isinstance(other, Unit):
            if self._same_kind(other):
                if self.unit == other.unit:
                    return self._rebuild(self.value - other.value, self.unit)
                elif _same_dimension(other.unit, self.unit):
                    return self._rebuild(self.value - _convert(other.value, other.unit, self.unit), self.unit)
                elif _same_dimension(self.unit, other.unit):
                    return self._rebuild(_convert(self.value, self.unit, other.unit) - other.value, other.unit)
                else:
                    raise NoConversionFoundError("from '" + self.unit + "' to '" + other.unit + "'")
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return other.kind(self.value - other.value, other.unit)
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value - other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value - other.value, self.unit)
            else:  # subtract different units
                return self, -other
        elif type(other) is tuple:
            result, flag = [], False
            for each in other:
                if type(each) is type(self):
                    result += [self - each]
                    flag = True
                else:
                    result += [-each]
            return tuple(result) if flag else tuple(result) + (self,)
        elif self.kind is Percentage:
            return self.kind((self.value - other) * 100, self.unit)
        elif isinstance(other, _numeric):
            return self.kind(self.value - other, self.unit)
        else:
            raise NotImplementedError(f"Subtraction of {type(self)} and {type(other)} not implemented.")

    def __rsub__(self, other):
        """Return the difference of another value and the current Unit object, handling unit conversions as necessary."""
        return self.__neg__() + other

    def __truediv__(self, other):
        """Return the quotient of the current Unit object and another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return other.__rtruediv__(self)  # it takes care of the units
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if isinstance(other, Unit):
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return units(self.value / other.value, _unit_inverse(other.unit))
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value / other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value / other.value, self.unit)
            elif self.unit == other.unit:
                return units(self.value / other.value, _unit_division(self.unit, other.unit))
            elif _same_dimension(other.unit, self.unit):
                return units(self.value / _convert(other.value, other.unit, self.unit),
                             _unit_division(self.unit, other.unit))
            else:
                factor = _base_factor(self.unit, other.unit)
                return units(self.value / (other.value * factor), _unit_division(self.unit, other.unit))
        elif type(other) is tuple:
            result = []
            for each in other:
                result += [self / each]
            return tuple(result)
        elif self.kind is Percentage:
            return self.kind(self.value / other * 100, self.unit)
        elif isinstance(other, _numeric):
            return units(self.value / other, self.unit)
        else:
            raise NotImplementedError(f"Division of {type(self)} by {type(other)} not implemented.")

    def __rtruediv__(self, other):
        """Return the quotient of another value and the current Unit object, handling unit conversions as necessary."""
        from .units.define import units
        from .units.unitless import Dimensionless, Percentage
        if self.kind is Percentage:
            return units(other / self.value * 100, self.unit)
        elif self.kind is Dimensionless:
            return units(other / self.value, self.unit)
        elif isinstance(other, _numeric):
            return units(other / self.value, _unit_inverse(self.unit))
        else:
            raise NotImplementedError(f"Division of {type(self)} by {type(other)} not implemented.")

    def __floordiv__(self, other):
        """Return the quotient of the current Unit object and another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return other.__rfloordiv__(self)  # it takes care of the units
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if isinstance(other, Unit):
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return units(self.value // other.value, _unit_inverse(other.unit))
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value // other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value // other.value, self.unit)
            elif self.unit == other.unit:
                return units(self.value // other.value, _unit_division(self.unit, other.unit))
            elif _same_dimension(other.unit, self.unit):
                return units(self.value // _convert(other.value, other.unit, self.unit),
                             _unit_division(self.unit, other.unit))
            else:
                factor = _base_factor(self.unit, other.unit)
                return units(self.value // (other.value * factor), _unit_division(self.unit, other.unit))
        elif type(other) is tuple:
            result = []
            for each in other:
                result += [self // each]
            return tuple(result)
        elif self.kind is Percentage:
            return self.kind(self.value // other * 100, self.unit)
        elif isinstance(other, _numeric):
            return self.kind(self.value // other, self.unit)
        else:
            raise NotImplementedError(f"Division of {type(self)} by {type(other)} not implemented.")

    def __rfloordiv__(self, other):
        """Return the quotient of another value and the current Unit object, handling unit conversions as necessary."""
        from .units.define import units
        from .units.unitless import Dimensionless, Percentage
        if self.kind is Percentage:
            return units(other // self.value * 100, self.unit)
        elif self.kind is Dimensionless:
            return units(other // self.value, self.unit)
        elif isinstance(other, _numeric):
            return units(other // self.value, _unit_inverse(self.unit))
        else:
            raise NotImplementedError(f"Division of {type(self)} by {type(other)} not implemented.")

    def __matmul__(self, other):
        """Return the quotient of the current Unit object and another value, without making unit conversions. Useful to calculate ratios of units."""
        if _is_simpandas(other):
            return other.__rmatmul__(self)  # it takes care of the units
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if isinstance(other, Unit):
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return units(self.value / other.value, _unit_inverse(other.unit))
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value / other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value / other.value, self.unit)
            else:
                return units(self.value / other.value, _reduce_units(_reduce_parentheses(f"{self.unit}/({other.unit})")))
        elif type(other) is tuple:
            result = []
            for each in other:
                result += [self / each]
            return tuple(result)
        elif self.kind is Percentage:
            return self.kind(self.value / other * 100, self.unit)
        elif isinstance(other, _numeric):
            return self.kind(self.value / other, self.unit)
        else:
            raise NotImplementedError(f"Division of {type(self)} by {type(other)} not implemented.")

    def __mod__(self, other):
        """Return the remainder of the current Unit object divided by another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return other.__rmod__(self)  # it takes care of the units
        from .units.unitless import Dimensionless, Percentage
        from .units.define import units
        if isinstance(other, Unit):
            if self.kind in (Dimensionless, Percentage) and other.kind not in (Dimensionless, Percentage):
                return other.kind(self.value % other.value, self.unit)
            elif self.kind is Percentage and other.kind in (Dimensionless, Percentage):
                return self.kind((self.value % other.value) * 100, self.unit)
            elif other.kind in (Dimensionless, Percentage):
                return self.kind(self.value % other.value, self.unit)
            elif self.unit == other.unit:
                return units(self.value % other.value, self.unit)
            elif _same_dimension(other.unit, self.unit):
                return units(self.value % _convert(other.value, other.unit, self.unit), self.unit)
            elif _same_dimension(_unit_base_power(other.unit)[0], _unit_base_power(self.unit)[0]):
                factor = _convert(1, _unit_base_power(other.unit)[0], _unit_base_power(self.unit)[0]) ** _unit_base_power(other.unit)[1]
                return units(self.value % (other.value * factor), self.unit)
            else:
                return units(self.value % other.value, self.unit)
        elif type(other) is tuple:
            result = []
            for each in other:
                result += [self % each]
            return tuple(result)
        elif self.kind is Percentage:
            return self.kind(self.value % other * 100, self.unit)
        elif isinstance(other, _numeric):
            return self.kind(self.value % other, self.unit)
        else:
            raise NotImplementedError(f"Module of {type(self)} when divided by {type(other)} not implemented.")

    def __lt__(self, other) -> bool:
        """Return whether the current Unit object is less than another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return NotImplemented  # they take care of the units
        if not isinstance(other, Unit):
            return self.value < other
        elif self._same_kind(other):
            return self.value < other.convert(self.unit).value
        else:
            msg = f"'<' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def __le__(self, other) -> bool:
        """Return whether the current Unit object is less than or equal to another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return NotImplemented  # they take care of the units
        if not isinstance(other, Unit):
            return self.value <= other
        elif self._same_kind(other):
            return self.value <= other.convert(self.unit).value
        else:
            msg = f"'<=' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def __eq__(self, other) -> bool:
        """Return whether the current Unit object is equal to another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return NotImplemented  # they take care of the units
        if not isinstance(other, Unit):
            return self.value == other
        elif self._same_kind(other):
            return self.value == other.convert(self.unit).value
        else:
            msg = f"'==' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def __ne__(self, other):
        """Return whether the current Unit object is not equal to another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return NotImplemented  # they take care of the units
        if not isinstance(other, Unit):
            return self.value != other
        elif self._same_kind(other):
            return self.value != other.convert(self.unit).value
        else:
            msg = f"'!=' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def __ge__(self, other):
        """Return whether the current Unit object is greater than or equal to another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return NotImplemented  # they take care of the units
        if not isinstance(other, Unit):
            return self.value >= other
        elif self._same_kind(other):
            return self.value >= other.convert(self.unit).value
        else:
            msg = f"'>=' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def __gt__(self, other):
        """Return whether the current Unit object is greater than another value, handling unit conversions as necessary."""
        if _is_simpandas(other):
            return NotImplemented  # they take care of the units
        if not isinstance(other, Unit):
            return self.value > other
        elif self._same_kind(other):
            return self.value > other.convert(self.unit).value
        else:
            msg = f"'>' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def __len__(self):
        """Return the length of the current Unit object's value. For scalar values, return 1."""
        try:
            return len(self.value)
        except TypeError:
            return 1

    def __round__(self, n=None):
        """Return the current Unit object rounded to the specified number of decimal places."""
        return self.kind(round(self.value, n), self.unit)

    def __getitem__(self, item):
        """Return a Unit object for a specific item in the current Unit object's value."""
        if type(item) is int:
            if item >= len(self):
                raise IndexError
        else:
            raise IndexError
        from .units.unitless import Percentage
        if self.kind is Percentage:
            return self.kind(self.value[item] * 100, self.unit)
        else:
            return self.kind(self.value[item], self.unit)

    def __iter__(self):
        """Iterate over the current Unit object's value. For scalar values, return an iterator with a single element."""
        if not hasattr(self.value, '__iter__'):
            return np.array((self.value,)).__iter__()
        else:
            return self.value.__iter__()

    def equals(self, other, precision:int=None):
        """Return whether the current Unit object is equal to another value, handling unit conversions as necessary. 
        If precision is specified, round both values to the specified number of decimal places before comparing."""
        if not isinstance(other, (Unit, Number) + _array_like):
            raise TypeError(f"'==' not supported between instances of '{type(self)}' and '{type(other)}'.")
        if precision is None:
            return self.__eq__(other)
        if not isinstance(other, Unit):
            return self.round(precision).__eq__(self.round(precision, value=other))
        elif self._same_kind(other):
            return self.round(precision).__eq__(other.convert(self.unit).round(precision))
        else:
            msg = f"'==' not supported between instances of '{type(self)}' and '{type(other)}'."
            raise TypeError(msg)

    def eq(self, other, precision: int = None):
        """Return whether the current Unit object is equal to another value, handling unit conversions as necessary. 
        If precision is specified, round both values to the specified number of decimal places before comparing."""
        return self.equals(other, precision)

    def get_unit(self):
        """Return the unit of the current Unit object."""
        return self.unit

    def get_units(self):
        """Return the units of the current Unit object."""
        return self.get_unit()

    def round(self, precision:int=0, *, value=None):
        """Return a new Unit object with the value rounded to the specified number of decimal places."""
        value_ = self.value if value is None else value
        def significants(v, i):
            """Return a float with the specified number of significant figures."""
            return float(f"{v:.{abs(i)}g}")
        from .units.define import units
        precision = int(precision)
        if precision >= 0 and hasattr(value_, 'round'):
            if _numpy_:
                value_ = value_.round(precision)
            else:
                raise NotImplementedError("operations on arrays without Numpy are not implemented.")
        elif precision >= 0:
            value_ = round(value_, precision)
        elif precision < 0 and hasattr(self.value, '__iter__'):
            if _numpy_:
                value_ = np.array([significants(each, precision) for each in value_])
            else:
                raise NotImplementedError("operations on arrays without Numpy are not implemented.")
        else:
            value_ = significants(value_, precision)
        return units(value_, self.units) if value is None else value_

    def check_value(self, value):
        """Validate the value for the current Unit object. 
        If the value is a list or tuple, convert it to a NumPy array. 
        If the value is another Unit object, use its value. 
        If the value is a number, return it as is. 
        If the value is an array-like object, return it as is. 
        Otherwise, raise a WrongValueError."""
        if type(value) in (list, tuple):
            try:
                return np.array(value)
            except TypeError:
                raise WrongValueError(str(value))
        elif isinstance(value, Unit):
            return value.value
        elif isinstance(value, Number):
            return value
        elif isinstance(value, _array_like):
            return value
        else:
            raise WrongValueError(str(value))

    def check_unit(self, units):
        """Check if the given units are valid for the current Unit object."""
        if type(units) is str:
            pass
        elif type(self) is units:
            return units.unit
        elif hasattr(units, 'units'):
            units = units.units
        else:
            raise WrongUnitsError(f"'{units}' for '{type(self)}'.")
        if units in self.kind.class_units:
            return units
        elif hasattr(self.kind, '_dynamic_validate') and self.kind._dynamic_validate(units):
            return units
        else:
            raise WrongUnitsError(f"'{units}' for '{type(self)}'.")



def is_Unit(obj) -> bool:
    """Return True if the given object is an instance of Unit, otherwise return False."""
    return isinstance(obj, Unit)


def valid_unit(unit_name:str) -> bool:
    """Return True if the given unit name is a valid unit, otherwise return False."""
    if unit_name is None or (type(unit_name) is str and unit_name.strip() in Unit._all_units_str):
        return True
    else:
        return False
