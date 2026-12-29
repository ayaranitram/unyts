#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Wed Jan 26 21:45:34 2023

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '0.5.31'
__release__ = 20250323
__all__ = ['Date']

from ..dictionaries import dictionary as _dictionary
from ..errors import WrongDateFormatError
from ..unit_class import Unit
from ..converter import convert as _convert
from .time import Time
from ..helpers.common_classes import unit_or_str, numeric
from numpy import datetime64, timedelta64


class Date(Unit):
    """A class to represent a date value with associated unit and name, supporting addition and subtraction with Time objects and extraction of year, month, and day components."""
    class_units = _dictionary['Date']
    __slots__ = ('__unit', '__value', 'name', 'kind')

    def __init__(self, value, units='date', name=None):
        """Initialize a Date object."""
        name = 'date' if name is None else name
        super().__init__(0, None, name)
        self.kind = Date
        self.value = self.check_date(value)
        self.unit = 'date'

    @property
    def value(self):
        """Return the value of the Date object."""
        return self.__value
    @value.setter
    def value(self, value):
        """Validate and set the value of the Date object."""
        self.__value = self.check_date(value)

    @property
    def values(self):
        """Return the values of the Date object."""
        return self.__value
    @values.setter
    def values(self, value):
        """Validate and set the values of the Date object."""
        self.__value = self.check_date(value)

    def __add__(self, other):
        """Add a Time object to the Date object."""
        if isinstance(other, Time):
            return Date(self.value + self._timedelta(other))
        return NotImplemented

    def __sub__(self, other):
        """Subtract a Time object, returning a Date, or another Date, returning the Time between them."""
        if isinstance(other, Time):
            return Date(self.value - self._timedelta(other))
        if isinstance(other, Date):
            return Time(float((self.value - other.value) / timedelta64(1, 'D')), 'day')
        return NotImplemented

    @staticmethod
    def _timedelta(time):
        """
        Convert a Time object to numpy timedelta64, using the coarsest unit that keeps it exact.
        Months and years are converted using their average length, as in any other conversion.
        """
        for unit, code in (('day', 'D'), ('second', 's'), ('us', 'us')):
            value = round(_convert(time.value, time.unit, unit), 6)
            if value == int(value):
                return timedelta64(int(value), code)
        return timedelta64(int(round(_convert(time.value, time.unit, 'nanosecond'))), 'ns')

    def year(self):
        """Return the year component of the Date object."""
        return self.value.astype(object).year

    def month(self):
        """Return the month component of the Date object."""
        return self.value.astype(object).month

    def day(self):
        """Return the day component of the Date object."""
        return self.value.astype(object).day

    def check_date(self, value):
        """Validate and return a numpy datetime64 object from a given value."""
        try:
            return datetime64(value)
        except Exception as e:
            raise WrongDateFormatError(repr(e))