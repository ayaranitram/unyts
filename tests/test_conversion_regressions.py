# -*- coding: utf-8 -*-
"""
Regression tests for conversions and unit arithmetic that used to return wrong results.
"""

import json
import os
import subprocess
import sys
import threading
import time

import numpy as np
import pandas as pd
import pytest

import unyts
from unyts import convert, convertible, set_density, set_fvf, units
from unyts import parameters
from unyts.converter import convert_for_SimPandas
from unyts.database import clean_memory, database_size, get_fvf, units_network
from unyts.dictionaries import dictionary
from unyts.errors import NoConversionFoundError
from unyts.helpers.unit_string_tools import reduce_parentheses, reduce_units
from unyts.operations import unit_division, unit_inverse, unit_power, unit_product
from unyts.parameters import unyts_parameters_
from unyts.searches import BFS, hybrid_BFS
from unyts.units.date import Date
from unyts.units.rates import Rate
from unyts.units.unitless import Percentage


@pytest.fixture(autouse=True)
def restore_parameters():
    """Restore the parameters that are changed by the tests."""
    names = ('density_', 'fvf_', 'cache_', 'timeout_', 'algorithm_', 'parallel_', 'threading_', 'multiprocessing_',
             'reload_', 'raise_error_')
    saved = {name: getattr(unyts_parameters_, name) for name in names}
    fvf = units_network.fvf
    yield
    for name, value in saved.items():
        setattr(unyts_parameters_, name, value)
    units_network.fvf = fvf
    clean_memory()


# ---------------------------------------------------------------- compound units

@pytest.mark.parametrize('from_unit, to_unit', [
    ('m', 'm/s'), ('km', 'm/day'), ('stb', 'stb/day'), ('sm3/day', 'sm3/day/bar'), ('m/s', 'm'), ('m*s', 'm/s'),
])
def test_different_dimensions_are_not_convertible(from_unit, to_unit):
    assert convertible(from_unit, to_unit) is False
    with pytest.raises(NoConversionFoundError):
        convert(5, from_unit, to_unit)


@pytest.mark.parametrize('value, from_unit, to_unit, expected', [
    (1, 'kg/m3', 'lb/ft3', 0.06242796),
    (1, 'stb/day/psi', 'sm3/day/bar', 2.305916),
    (3600, 'm/h', 'm/s', 1),
    (1, '1/day', '1/hour', 1 / 24),
    (2, 's/m', 'km/h', 1.8),  # the reciprocal is 0.5 m/s
    (2, 's/m', 'm/s', 0.5),
    (1, 'kg/(m*s)', 'g/(cm*s)', 10),
    (1, 'kg/m*h', 'kg/m*s', 3600),
])
def test_compound_conversions(value, from_unit, to_unit, expected):
    assert convert(value, from_unit, to_unit) == pytest.approx(expected, rel=1e-5)
    assert convert(None, from_unit, to_unit)(value) == pytest.approx(expected, rel=1e-5)


@pytest.mark.parametrize('unit, expected', [
    ('a/(b*c)/(d*e)', 'a/b/c/d/e'),
    ('a/(b*c)*(d*e)', 'a/b/c*d*e'),
    ('a/(b/(c/(d*e)))', 'a/b*c/d/e'),
    ('1/(a*b)', '1/a/b'),
    ('(m/s)2', 'm2/s2'),
    ('kg/(m/s2)2', 'kg/m2*s4'),
    ('((m/s)2*kg)3', 'm6*kg3/s6'),
])
def test_reduce_parentheses(unit, expected):
    assert reduce_parentheses(unit) == expected


# ---------------------------------------------------------------- unit names

def test_ambiguous_case_is_not_guessed():
    assert convert(1, 'MPa', 'psi') == pytest.approx(145.0377, rel=1e-5)
    for wrong in ('MPA', 'mpa'):
        with pytest.raises(NoConversionFoundError):
            convert(1, wrong, 'psi')
    # all the possible matches of these names are the same unit
    assert convert(1, 'KPA', 'psi') == pytest.approx(0.1450377, rel=1e-5)
    assert convert(1, 'RM3', 'SM3') == pytest.approx(1 / get_fvf())


@pytest.mark.parametrize('value, from_unit, to_unit, expected', [
    (1, 'psi/"', 'psi/ft', 12),
    (12, 'psi/ft', 'psi/"', 1),
    (1, "psi/'", 'psi/ft', 1),
    (1, 'degrees F/"', 'degrees F/ft', 12),
    (12, '"', "'", 1),
    (1, "'m'", '"cm"', 100),
    (1, ' (m) ', 'cm', 100),
])
def test_quotes_and_inch_marks(value, from_unit, to_unit, expected):
    assert convert(value, from_unit, to_unit) == pytest.approx(expected)


def test_unknown_unit_raises_no_conversion_error():
    with pytest.raises(NoConversionFoundError):
        convert(1, 'not_a_unit', 'km/h')
    assert convertible('not_a_unit', 'km/h') is False


# ---------------------------------------------------------------- density and FVF

def test_density_applies_to_rates():
    set_density(0.8, 'g/cm3')
    assert convert(1, 'm3', 'kg') == pytest.approx(800)
    assert convert(1, 'm3/day', 'kg/day') == pytest.approx(800)
    assert convert(1, 'l/s', 'kg/s') == pytest.approx(0.8)
    assert convert(800, 'kg/day', 'm3/day') == pytest.approx(1)
    assert convert(1, 'm3/day', 'kg/hour') == pytest.approx(800 / 24)
    assert convert(1, 'kJ/m3', 'kJ/kg') == pytest.approx(1 / 800)
    assert convert(1, 'stbd', 'kg/day') == pytest.approx(convert(1, 'stb', 'kg'))
    assert convert(None, 'm3/day', 'kg/day')(2) == pytest.approx(1600)
    assert convert_for_SimPandas(np.array([1.0, 2.0]), 'm3', 'kg').tolist() == pytest.approx([800, 1600])
    assert convertible('m3', 'kg') and convertible('m3/day', 'kg/day')


@pytest.mark.parametrize('value, from_unit, to_unit, expected', [
    (1, 'rb', 'rm3', 0.158987294928),
    (1, 'rm3', 'rb', 6.28981077),
    (1, 'rm3', 'rcc', 1e6),
    (1, 'rb', 'rcc', 158987.294928),
    (1, 'rcc', 'rm3', 1e-6),
    (1, 'recc', 'RCC', 1),
    (24, 'rb/day', 'rcc/hr', 158987.294928),
    (158987.294928, 'rcc/hr', 'rb/day', 24),
])
def test_reservoir_volumes(value, from_unit, to_unit, expected):
    set_fvf(2)  # conversions between reservoir volumes don't use the FVF
    assert convert(value, from_unit, to_unit) == pytest.approx(expected, rel=1e-5)


def test_reservoir_to_standard_cubic_centimeter_uses_fvf():
    set_fvf(2)
    assert convert(1, 'rcc', 'scc') == pytest.approx(0.5)
    assert convert(1, 'scc', 'rcc') == pytest.approx(2)


def test_ounce_does_not_join_volume_and_weight():
    get = units_network.get_node
    assert BFS(units_network, get('cubic meter'), get('kilogram')) is None
    assert convert(1, 'oz', 'g') == pytest.approx(28.349523125)
    assert convert(1, 'oz', 'ml') == pytest.approx(29.5735, rel=1e-5)
    assert convert(1, 'wt oz', 'g') == pytest.approx(28.349523125)
    assert convert(1, 'OUNCES', 'g') == pytest.approx(28.349523125)
    assert convert(1, 'ozs', 'ml') == pytest.approx(29.5735, rel=1e-5)


def test_density_is_not_used_in_arithmetic():
    result = units(2, 'm3') * units(3, 'kg')
    assert result.value == 6
    assert result.unit == 'm3*kg'


def test_fvf_change_is_applied_to_cached_rates():
    unyts_parameters_.cache_ = True
    set_fvf(1)
    assert convert(1, 'rm3/day', 'sm3/day') == pytest.approx(1)
    set_fvf(2)
    assert convert(1, 'rm3/day', 'sm3/day') == pytest.approx(0.5)
    assert convert(1, 'rb/day', 'sm3/day') == pytest.approx(convert(1, 'rb', 'sm3'))
    # other conversions are still memorized
    convert(1, 'km/h', 'm/s')
    assert ('km/h', 'm/s') in units_network.memory


@pytest.mark.parametrize('from_unit, to_unit, expected', [
    ('light year', 'm', 9.4607304725808e15),
    ('kilogram mass', 'kgf', 1),
    ('kgf', 'kilogram mass', 1),
    ('kilogram mass', 'N', 9.80665),
])
def test_factors(from_unit, to_unit, expected):
    assert convert(1, from_unit, to_unit) == pytest.approx(expected)


@pytest.mark.parametrize('unit, kilograms', [
    ('t', 1000), ('tonne', 1000), ('metric ton', 1000), ('LT', 1016.0469088), ('long ton', 1016.0469088),
    ('ton', 1016.0469088), ('short ton', 907.18474),
])
def test_tons(unit, kilograms):
    assert convert(1, unit, 'kg') == pytest.approx(kilograms)
    assert convert(1, f'{unit}/day', 'kg/day') == pytest.approx(kilograms)


def test_ton_warning_is_shown_once(monkeypatch):
    messages = []
    monkeypatch.setattr('unyts.converter._warned_tons', set())
    monkeypatch.setattr('unyts.converter.logger.warning', messages.append)
    for unit in ('ton', 'ton/day', 't', 'USton', 'long ton', 'photon'):
        try:
            convert(1, unit, 'kg/day' if '/' in unit else 'kg')
        except NoConversionFoundError:
            pass
    assert len(messages) == 1 and "'ton' is taken as the long ton" in messages[0]


# ---------------------------------------------------------------- value types

def test_pandas_objects_are_preserved():
    series = convert(pd.Series([1., 2.], index=['a', 'b'], name='x'), 'm', 'cm')
    pd.testing.assert_series_equal(series, pd.Series([100., 200.], index=['a', 'b'], name='x'))
    frame = convert(pd.DataFrame({'x': [1., 2.]}), 'km/h', 'm/h')
    pd.testing.assert_frame_equal(frame, pd.DataFrame({'x': [1000., 2000.]}))
    assert isinstance(convert([1, 2], 'm', 'cm'), np.ndarray)


@pytest.mark.parametrize('number', [np.int64(5), np.int32(5), np.float32(5), np.float64(5)])
def test_numpy_scalars(number):
    assert convert(number, 'm', 'cm') == pytest.approx(500)
    assert units(number, 'm').to('cm').value == pytest.approx(500)


# ---------------------------------------------------------------- arithmetic

def test_percentage_arithmetic():
    half, tenth = units(50, '%'), units(10, '%')
    for result, expected in ((half + tenth, 0.6), (half - tenth, 0.4), (round(units(50.4, '%'), 0), 0.5),
                             (units(50.4, '%').round(0), 0.5), (sum([half, tenth]), 0.6)):
        assert type(result) is Percentage
        assert result.value == pytest.approx(expected)
    assert str(half + tenth) == '60.0_%'


@pytest.mark.parametrize('unit, expected', [
    ('m', 'm-1'), ('m2', 'm-2'), ('s-1', 's'), ('m/s', 's/m'), ('m/s2', 's2/m'), ('kg*m/s2', 's2/kg/m'),
    ('stb/day/psi', 'psi*day/stb'), ('1/s', 's'),
])
def test_unit_inverse(unit, expected):
    assert unit_inverse(unit) == expected


def test_inverse_units():
    assert (10 / units(2, 'm/s')).unit == 's/m'
    assert (10 / units(2, 'm2')).unit == 'm-2'
    assert (10 // units(3, 'm/s')).unit == 's/m'
    assert unit_division('s-1', 'm') == '1/s/m'
    assert (units(3, 'm/s') ** 2).unit == 'm2/s2'


@pytest.mark.parametrize('unit, power, expected', [
    ('m/day', 2, 'm2/day2'), ('m/day', -1, 'day/m'), ('m2/day', 0.5, 'm/day0.5'), ('m2', 0.5, 'm'), ('m0.5', 2, 'm'),
    ('kg*m/s2', 2, 'kg2*m2/s4'), ('(m/day)2', 2, 'm4/day4'), ('m/day', 1, 'm/day'), ('m/day', 0, 'dimensionless'),
    ('1/day', 2, '1/day2'),
])
def test_unit_power(unit, power, expected):
    assert unit_power(unit, power) == expected


@pytest.mark.parametrize('unit1, unit2, expected', [
    ('m/day', 'm/day', 'm2/day2'), ('m0.5', 'm0.5', 'm'), ('m2', 'm2', 'm4'), ('m', 'm', 'm2'), ('m1.5', 'm', 'm2.5'),
    ('stb/day', 'day', 'stb'), ('stb/day', 'days', 'stb'), ('sm3/hour', 'hours', 'sm3'),
    ('stb/day', 'hours', 'stb/day*hours'),  # the factor 24 can't be included in the name
])
def test_unit_product(unit1, unit2, expected):
    assert unit_product(unit1, unit2) == expected


def test_square_of_rate():
    square = units(3, 'm/day') ** 2
    assert (square.value, square.unit) == (9, 'm2/day2')
    product = units(3, 'm/day') * units(3, 'm/day')
    assert (product.value, product.unit) == (9, 'm2/day2')
    for unit in ('m2/day2', '(m/day)2'):
        assert convert(9, unit, '(ft/day)2') == pytest.approx(9 / 0.3048 ** 2)
        assert convert(9, unit, 'm2/hour2') == pytest.approx(9 / 24 ** 2)
    assert convert(1, 'day2', 'hour2') == pytest.approx(576)
    assert not convertible('day2', 'hour3')


def test_rate_by_time():
    volume = units(2, 'stb/day') * units(3, 'days')
    assert (volume.value, volume.unit) == (6, 'stb')


def test_dimensionless_with_units():
    one = units(1, 'dimensionless')
    assert str(one + units(2, 'm')) == '3_m'
    assert str(one - units(3, 'm')) == '-2_m'
    ratio = units(6, 'dimensionless') / units(2, 'm')
    assert (ratio.value, ratio.unit) == (3, 'm-1')
    assert (units(7, 'dimensionless') // units(2, 'm')).value == 3
    assert (units(6, 'dimensionless') @ units(2, 'm')).value == 3


def test_subtract_tuples():
    assert list(map(str, units(5, 'm') - (units(1, 'm'), units(3, 's')))) == ['4_m', '-3_s']
    assert list(map(str, units(5, 'm') - (units(3, 's'),))) == ['-3_s', '5_m']
    assert list(map(str, units(5, 'm') - units(3, 's'))) == ['5_m', '-3_s']


def test_date_arithmetic():
    date = units('2024-01-01', 'date')
    assert (date + units(1, 'day')).value == np.datetime64('2024-01-02')
    assert (date + units(1, 'week')).value == np.datetime64('2024-01-08')
    assert (date - units(12, 'hours')).value == np.datetime64('2023-12-31T12:00')
    difference = units('2024-03-01', 'date') - date
    assert str(difference) == '60.0_day'
    assert type(date + units(1, 'day')) is Date
    with pytest.raises(TypeError):
        date - 1


def test_frequency_names():
    assert units(1, '1/day').kind.__name__ == 'Frequency'
    assert not [name for name in dictionary['Frequency'] if name.startswith("'")]


# ---------------------------------------------------------------- settings, search and cache

@pytest.mark.parametrize('timeout', [False, -1])
def test_no_timeout_is_unlimited(timeout):
    parameters.set_timeout(timeout)
    assert convert(1, 'yard', 'league') == pytest.approx(0.9144 / 4828.032)


def test_set_density_from_text():
    set_density('800, kg/m3')
    assert unyts_parameters_.density_ == pytest.approx(0.8)
    with pytest.raises(ValueError):
        set_density('abc, kg/m3')


def test_parameters_in_read_only_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(parameters, 'ini_path', tmp_path / 'missing' / 'parameters.ini')
    monkeypatch.setattr(parameters, 'ini_backup', tmp_path / 'missing' / 'parameters.backup')
    monkeypatch.setattr(unyts_parameters_, '_write_failed', False)
    unyts_parameters_.save_params()
    set_density(0.9)
    assert convert(1, 'm3', 'kg') == pytest.approx(900)


@pytest.mark.parametrize('parallel', [False, True])
def test_hybrid_search_ends_when_searches_fail(monkeypatch, parallel):
    def fail(*args, **kwargs):
        raise RuntimeError('search failed')
    start, end = units_network.get_node('meter'), units_network.get_node('foot')
    unyts_parameters_.set_parallel(parallel)
    unyts_parameters_.reset_start_time()
    assert hybrid_BFS(units_network, start, end)[-1] is end
    monkeypatch.setattr('unyts.searches.BFS', fail)
    monkeypatch.setattr('unyts.searches.lean_BFS', fail)
    assert hybrid_BFS(units_network, start, end) is None


def test_not_convertible_is_remembered():
    unyts_parameters_.cache_ = True
    assert not convertible('stb/day', 'psia')
    start = time.perf_counter()
    assert not any(convertible('stb/day', 'psia') for _ in range(100))
    assert time.perf_counter() - start < 1


def test_new_conversion_replaces_remembered_failures():
    unyts_parameters_.cache_ = True
    unyts.set_unit('regression_box')
    assert not convertible('regression_box', 'm3')
    assert not convertible('regression_box/day', 'm3/day')
    unyts.set_conversion('regression_box', 'm3', lambda x: x * 4)
    assert convert(1, 'regression_box', 'liter') == pytest.approx(4000)
    assert convert(1, 'regression_box/day', 'm3/day') == pytest.approx(4)


def test_units_list_does_not_wait_without_a_thread(monkeypatch):
    from unyts import dictionaries
    monkeypatch.setattr(dictionaries, '_all_units_cache', None)
    monkeypatch.setattr(dictionaries, '_all_units_cache_event', threading.Event())
    monkeypatch.setattr(dictionaries, '_all_units_cache_thread', None)
    start = time.perf_counter()
    assert 'stb/day' in dictionaries._all_units()
    assert time.perf_counter() - start < 15


def test_database_size():
    nodes, edges, names = database_size()
    assert nodes == len(units_network.edges)
    assert edges == sum(len(units_network.children_of(node)) for node in units_network.edges)
    assert names == sum(len(each) for each in dictionary.values())


@pytest.mark.parametrize('from_unit, to_unit', [('m', 'm'), ('m', 'meter'), ('ft/day', 'ft/day'), ('m', 'ft')])
def test_result_is_independent_of_the_input(from_unit, to_unit):
    for value in (np.array([1., 2.]), pd.Series([1., 2.])):
        result = convert(value, from_unit, to_unit)
        result += 10
        assert list(value) == [1., 2.]


@pytest.mark.parametrize('value, from_unit, to_unit, expected', [
    (2, 'day-1', '1/day', 2), (24, 'day-1', '1/hour', 1), (24, '1/day', 'hour-1', 1), (24, 'm*day-1', 'm/hour', 1),
    (1, 's-2', '1/s2', 1), (1, 'm', 'm*s/s', 1), (1, 'ft*s/s', 'm', 0.3048), (1, 'stb/day', 'stb*day/day/day', 1),
    (0, 's/m', 'km/h', float('inf')),
])
def test_negative_powers_and_cancelled_parts(value, from_unit, to_unit, expected):
    assert convertible(from_unit, to_unit)
    assert convert(value, from_unit, to_unit) == pytest.approx(expected)


@pytest.mark.parametrize('from_unit, to_unit', [
    ('*', '/'), ('/', 'm'), ('m', '*'), (None, 'm'), ('m', None), ('day-1', 'hour'), ('m3/m3', 'kg/kg*s'), ('m*s/s', 's'),
])
def test_units_without_conversion(from_unit, to_unit):
    assert convertible(from_unit, to_unit) is False
    with pytest.raises(NoConversionFoundError):
        convert(1, from_unit, to_unit)


def test_numpy_powers_and_inverse():
    for power in (2, np.int64(2), np.float64(2)):
        result = units(3, 'm/s') ** power
        assert (result.value, result.unit) == (9, 'm2/s2')
    assert (1 / units(2, 'day')).to('1/hour').value == pytest.approx(1 / 48)


@pytest.mark.parametrize('unit1, unit2, expected', [
    ('stb/day', 'stb/day', 'dimensionless'), ('m/s', 'ft/s', 'dimensionless'), ('m/s2', 'm/s2', 'dimensionless'),
    ('m', 'm/s', 's'), ('stb/day', 'stb', '1/day'), ('kg*m/s', 'kg*m/s', 'dimensionless'),
])
def test_division_of_ratios(unit1, unit2, expected):
    assert unit_division(unit1, unit2) == expected


def test_reduce_units_repeated_parts():
    assert reduce_units('stb/day/stb*day') == 'dimensionless'
    assert reduce_units('m*m/m/m') == 'dimensionless'
    assert reduce_units('m*m*s/m') == 'm*s'
    assert reduce_units('kg/m/s*m') == 'kg/s'
    assert reduce_units('m**2/s') == 'm**2/s'
    assert reduce_units('m**2/s/m**2') == '1/s'
    assert reduce_units('m^2/s*s') == 'm^2'


def test_ratio_without_conversion():
    result = units(6, 'm/s') @ units(2, 'km/s')
    assert (result.value, result.unit) == (3, 'm/km')


@pytest.mark.parametrize('unit1, unit2, product, ratio', [
    ('m/s', 's/m', (8, 'dimensionless'), (2, 'm2/s2')), ('stb/day', 'day/stb', (8, 'dimensionless'), (2, 'stb2/day2')),
])
def test_operations_do_not_use_the_reciprocal(unit1, unit2, product, ratio):
    assert convertible(unit1, unit2) is True
    assert convertible(unit1, unit2, use_density=False) is False
    result = units(4, unit1) * units(2, unit2)
    assert (result.value, result.unit) == product
    assert (units(4, unit1) / units(2, unit2)).value == ratio[0]


@pytest.mark.parametrize('value1, unit1, operator, value2, unit2, value, unit', [
    (2, 'ft3/day', '/', 5, 'ft/day', 0.4, 'ft2'), (2, 'm2/s', '*', 5, 'ft/day', 10, 'm2/s*ft/day'),
    (2, 'm3/day', '/', 5, 's/m', 0.4, 'm4/day/s'), (2, 'hour', '*', 5, '1/s2', 10, 'hour/s2'),
    (2, 'hour', '/', 5, '1/s2', 0.4, 'hour*s2'), (2, 'm3*day-1', '*', 5, 'day', 10, 'm3'),
    (2, 'day', '/', 5, 'g*lb-1', 0.4, 'day/g*lb'), (2, 'stb/day/day', '*', 5, 'days', 10, 'stb/day'),
    (2, 'lb/ft3', '*', 5, 'cf', 10, 'lb'), (2, 'm', '*', 1, 'ft2', 0.18580608, 'm3'), (2, 'm', '/', 5, 's', 0.4, 'm/s'),
    (2, 'm³/s', '*', 5, 's', 10, 'm3'), (2, 'm3*day-1', '*', 5, 'm3*day-1', 10, 'm6*day-2'),
])
def test_operations_part_by_part(value1, unit1, operator, value2, unit2, value, unit):
    first, second = units(value1, unit1), units(value2, unit2)
    result = first * second if operator == '*' else first / second
    assert result.value == pytest.approx(value)
    assert result.unit == unit
    # the name does not tell if the values were converted, so units that need a factor must be there with their names
    assert (unit_product if operator == '*' else unit_division)(unit1, unit2) == unit


@pytest.mark.parametrize('unit, expected', [('m0.5', 'm-0.5'), ('g*lb-1', 'lb/g'), ('m-2', 'm2')])
def test_inverse_of_powers(unit, expected):
    assert unit_inverse(unit) == expected


@pytest.mark.parametrize('value, unit1, unit2, expected', [
    (1, 'lbf/in2', 'psi', 1), (1, 'lbf/ft2', 'psi', 1 / 144), (1, 'N/m2', 'psi', 1.450377e-4), (1, 'psi', 'N/m2', 6894.757),
    (1, 'kgf/cm2', 'psi', 14.22334), (1, 'psi', 'kgf/cm2', 0.0703070), (0, 'kgf/cm2', 'psig', -14.69595),
    (0, 'psig', 'kgf/cm2', 1.033227), (1, 'kgf/cm2', 'kPa', 98.0665), (0, 'barg', 'N/m2', 101325),
])
def test_conversions_of_ratios(value, unit1, unit2, expected):
    assert convert(value, unit1, unit2) == pytest.approx(expected, rel=1e-5)


def test_dimensionless_is_not_other_dimension():
    assert convert(3, 'fraction', 'm') == 3  # to assign units
    assert convertible('fraction', 'm') is True
    assert convertible('fraction', 'm', use_density=False) is False
    assert convertible('fraction', '%', use_density=False) is True


def test_convert_unit_to_its_reciprocal():
    result = units(4, 'm/s').to('s/m')
    assert (result.value, result.unit) == (0.25, 's/m')
    assert type(units(4, 'm/s').to('km/h')) is type(units(4, 'm/s'))


def test_mass_and_volume_rates_are_checked_fast():
    start = time.time()
    assert convertible('kg/day', 'stb/day', use_density=False) is False
    assert time.time() - start < 10


@pytest.mark.parametrize('value, from_unit, to_unit, direct, reciprocal', [
    (3, 'kg/lb', 'lb/kg', 14.58108271, 1 / 3), (3, 'kg/lb', 'lb/g', 0.01458108271, 1 / 3000),
    (10, 'scf/stb', 'stb/scf', 0.3172231202, 0.1), (50000, 'scf/stb', 'stb/MMscf', 1586115601.18, 20),
    (50000, 'scf/stb', 'gal/Mscf', 66616855.25, 0.84), (3, 'g/kg', 'kg/g', 3e-6, 1 / 3),
    (2500, 'sm3/sm3', 'sm3/ksm3', 2500000, 0.4), (4, 'C/F', 'F/C', 12.96, 0.25),
    # there is no direct conversion between these, both give the reciprocal
    (4, 'm/s', 's/m', 0.25, 0.25), (800, 'kg/m3', 'm3/kg', 0.00125, 0.00125), (4, 'm/s', 's/km', 250, 250),
])
def test_direct_conversion_and_reciprocal_of_ratios(value, from_unit, to_unit, direct, reciprocal):
    assert convert(value, from_unit, to_unit) == pytest.approx(direct)
    assert convert(None, from_unit, to_unit)(value) == pytest.approx(direct)
    assert units(value, from_unit).to(to_unit).value == pytest.approx(direct)
    assert convert(value, from_unit, to_unit, reciprocal=True) == pytest.approx(reciprocal)
    assert convert(None, from_unit, to_unit, reciprocal=True)(value) == pytest.approx(reciprocal)
    assert convert(np.array([value, 0.0]), from_unit, to_unit, reciprocal=True).tolist() == [pytest.approx(reciprocal), float('inf')]
    unit = units(value, from_unit)
    for inverse in (unit.reciprocal(), 1 / unit, unit ** -1):
        assert inverse.unit == (1 / unit).unit
        assert inverse.to(to_unit).value == pytest.approx(reciprocal)


def test_reciprocal_of_other_units():
    for unit, value, name in (('m', 0.25, 'm-1'), ('day-1', 0.25, 'day'), ('dimensionless', 0.25, 'dimensionless')):
        for inverse in (units(4, unit).reciprocal(), 1 / units(4, unit), units(4, unit) ** -1):
            assert (inverse.value, inverse.unit) == (value, name)
    assert (units(4, 'dimensionless') ** 2).unit == 'dimensionless'
    assert (units(np.array([2, 4]), 'm') ** -1).value.tolist() == [0.5, 0.25]
    assert convert(25, '%', 'fraction', reciprocal=True) == 4
    assert convert(25, '%', '%', reciprocal=True) == 400
    assert convert(0, 'scf/stb', 'stb/scf', reciprocal=True) == float('inf')
    with pytest.raises(NoConversionFoundError):
        convert(4, 'scf/stb', 'm', reciprocal=True)


def test_arithmetic_does_not_mix_a_ratio_with_its_reciprocal():
    ratio = units(50000, 'scf/stb')
    assert ((ratio * ratio.reciprocal()).value, (ratio * ratio.reciprocal()).unit) == (1, 'dimensionless')
    assert not convertible('scf/stb', 'stb/scf', use_density=False)
    assert convertible('scf/stb', 'stb/scf')
    with pytest.raises(NoConversionFoundError):
        ratio + ratio.reciprocal()


def test_warning_for_swapped_ratios(monkeypatch):
    from unyts import converter
    messages = []
    monkeypatch.setattr(converter, '_checked_ratios', set())
    monkeypatch.setattr(converter.logger, 'warning', lambda message, *_: messages.append(message))
    for from_unit, to_unit in (('m/s', 's/m'), ('g/kg', 'mg/g'), ('ft/mile', 'in/ft'), ('scf/stb', 'sm3/sm3'),
                               ('kg/lb', 'g/kg'), ('scf/stb', 'Mscf/stb'), ('stb/day', 'sm3/day')):
        convert(1, from_unit, to_unit)
    convert(1, 'kg/lb', 'lb/kg', reciprocal=True)
    units(1, 'kg/lb').reciprocal().to('lb/g')
    assert messages == []
    for from_unit, to_unit in (('kg/lb', 'lb/kg'), ('scf/stb', 'stb/MMscf'), ('g/kg', 'kg/g')):
        convert(1, from_unit, to_unit)
        convert(1, from_unit, to_unit)  # shown only once
        assert len(messages) == 1 and 'reciprocal=True' in messages.pop()


def test_same_units_written_in_other_way():
    rate, other = units(2, '1/day'), units(3, 'day-1')
    for unit1, unit2 in (('1/day', 'day-1'), ('m3/day', 'm3*day-1'), ('m/s', 's-1*m'), ('day-1', '1/day')):
        result = units(2, unit1).to(unit2)
        assert (result.value, result.unit) == (pytest.approx(2), unit2)
    assert ((rate + other).value, (rate + other).unit) == (5, '1/day')
    assert ((other + rate).value, (other + rate).unit) == (5, 'day-1')
    assert ((rate - other).value, (rate - other).unit) == (-1, '1/day')
    assert rate < other and rate <= other and other > rate and other >= rate and rate != other
    assert units(24, '1/day') == units(1, 'hour-1')
    # different dimensions are not added or compared
    assert type(units(2, 'm') + other) is tuple
    with pytest.raises(TypeError):
        units(2, 'm') < other


def test_operations_with_simpandas_objects():
    # simpandas objects are Series, but they must operate with the units before being used as numbers
    class Sim(pd.Series):
        type = 'SimSeries'

        def _reflected(self, other):
            return 'operated by SimSeries'
        __radd__ = __rsub__ = __rmul__ = __rtruediv__ = __rfloordiv__ = __rmod__ = __rmatmul__ = _reflected
    for unit in (units(7, '%'), units(7, 'fraction'), units(7, 'm'), units(7, 'm/s'), units(7, 'W')):
        sim = Sim([1.0, 2.0])
        for result in (unit + sim, unit - sim, unit * sim, unit / sim, unit // sim, unit % sim, unit @ sim):
            assert result == 'operated by SimSeries'
        with pytest.raises(NotImplementedError):
            unit ** sim


def test_comparison_with_simpandas_objects():
    class Sim:
        type = 'SimSeries'

        def __lt__(self, other):
            return 'compared by SimSeries'
        __gt__ = __le__ = __ge__ = __eq__ = __ne__ = __lt__
    unit = units(1, 'm')
    for result in (unit < Sim(), unit <= Sim(), unit > Sim(), unit >= Sim(), unit == Sim(), unit != Sim()):
        assert result == 'compared by SimSeries'


def test_nodes_are_updated_with_the_network():
    from unyts.network import UDigraph, UNode
    graph = UDigraph()
    graph.add_node(UNode('m'))
    assert graph.has_node('m')
    node = UNode('m')
    graph.edges = {node: ([], [])}
    assert graph.get_node('m') is node


def test_search_memory_of_other_version(tmp_path, monkeypatch):
    pytest.importorskip('cloudpickle')
    from cloudpickle import dump
    from unyts.network import UDigraph
    monkeypatch.setattr(type(unyts_parameters_), 'get_user_folder', lambda self: f"{tmp_path}{os.sep}")
    path = tmp_path / 'search_memory.cache'
    old = {('t', 'kg'): 1016}
    graph = UDigraph()
    for content in (old, {'unyts_version': '0.0.1', 'memory': old}):
        with open(path, 'wb') as f:
            dump(content, f)
        graph.load_memory()
        assert graph.memory == {}
    graph.load_memory(str(path))  # requested by the user
    assert graph.memory == old
    graph.save_memory()
    other = UDigraph()
    other.load_memory()
    assert other.memory == old


def test_cache_is_not_current_if_the_network_is_not_saved(tmp_path, monkeypatch):
    from unyts import database
    monkeypatch.setattr(type(unyts_parameters_), 'get_user_folder', lambda self: f"{tmp_path}{os.sep}")

    def fail(*args):
        raise OSError('locked')
    monkeypatch.setattr(database, 'cloudpickle_dump', fail, raising=False)
    database._save_cache_async()
    assert (tmp_path / 'units_dictionary.cache').is_file()
    assert not unyts_parameters_.is_cache_current()


def _run(code, folder):
    """Run code in a new process that uses the copy of unyts from the folder."""
    env = {**os.environ, 'PYTHONPATH': str(folder), 'PYTHONIOENCODING': 'utf-8'}
    result = subprocess.run([sys.executable, '-c', code], env=env, cwd=folder, capture_output=True, text=True,
                            encoding='utf-8', timeout=120)
    assert result.returncode == 0, result.stderr
    return result.stdout + result.stderr


def test_cache_files_are_rebuilt(tmp_path):
    """The network is rebuilt on request, if the version changed or if the cache is damaged."""
    pytest.importorskip('cloudpickle')
    import shutil
    package = tmp_path / 'unyts'
    shutil.copytree(os.path.dirname(unyts.__file__), package,
                    ignore=shutil.ignore_patterns('*.cache', '__pycache__', 'parameters.backup'))
    ini = package / 'parameters.ini'
    ini.write_text(json.dumps({**json.loads(ini.read_text()), 'cache': True, 'reload': False}))
    version = package / 'cache_version.cache'
    wait = "import time\nwhile not __import__('os').path.isfile(r'%s'): time.sleep(0.05)\n" % version
    run = "import unyts; print('value', unyts.convert(1, 'ft', 'm'))\n"
    built, loaded = 'preparing units network', 'network loaded from cache'

    assert built in _run(run + wait, tmp_path)
    assert loaded in _run(run, tmp_path)

    ini.write_text(json.dumps({**json.loads(ini.read_text()), 'reload': True}))
    assert built in _run(run, tmp_path)

    version.write_text('"0.0.1"')
    assert built in _run(run + "import time; time.sleep(3)", tmp_path)
    assert loaded in _run(run, tmp_path)

    (package / 'units_network.cache').write_bytes(b'garbage')
    output = _run(run, tmp_path)
    assert 'Failed to load from cache' in output and 'value 0.3048' in output


def test_all_volume_names_are_convertible():
    from unyts.dictionaries import dictionary
    missing = []
    for name in dictionary['Volume']:
        try:
            unyts.convert(1.0, name, 'm3')
        except unyts.errors.NoConversionFoundError:
            missing.append(name)
    assert missing == []


@pytest.mark.parametrize('from_unit, to_unit, expected', [
    ('cubic rod', 'ft3', 16.5 ** 3), ('rd³', 'cubic yard', 5.5 ** 3), ('rod^3', 'rd3', 1),
    ('oil gallon', 'gal', 1), ('oil barrel', 'oil gallon', 42),
    ('USounce', 'ozUS', 1), ('UKounce', 'ozUK', 1), ('gallonUK', 'UKounces', 160),
    ('stm³', 'sm3', 1), ('STM^3', 'sm3', 1), ('KSTM³', 'sm3', 1e3), ('MSTM^3', 'sm3', 1e6),
])
def test_volume_names(from_unit, to_unit, expected):
    assert unyts.convert(1.0, from_unit, to_unit) == pytest.approx(expected)


def test_density_for_one_conversion():
    before = unyts.get_density()
    set_density(0.997)
    try:
        assert convert(1, 'm3', 'kg', density=0.85) == pytest.approx(850)
        assert convert(850, 'kg', 'm3', density=0.85) == pytest.approx(1)
        assert convert(2, 'm3/day', 'kg/day', density=0.85) == pytest.approx(1700)
        assert convert(1700, 'kg/day', 'm3/day', density=0.85) == pytest.approx(2)
        for density in (units(850, 'kg/m3'), '850 kg/m3', '850,kg/m3'):
            assert convert(1, 'm3', 'kg', density=density) == pytest.approx(850)
        # functions, arrays and Series
        function = convert(None, 'm3', 'kg', density=0.85)
        assert convert(1, 'm3', 'kg', density=0.7) == pytest.approx(700)
        assert function(2) == pytest.approx(1700)
        np.testing.assert_allclose(convert(np.array([1., 2.]), 'm3', 'kg', density=0.85), [850, 1700])
        series = convert(pd.Series([1., 2.], index=['a', 'b']), 'm3', 'kg', density=0.85)
        assert series['b'] == pytest.approx(1700)
        # reciprocal: 0.5 day/m3 is 2 m3/day
        assert convert(0.5, 'day/m3', 'kg/day', reciprocal=True, density=0.85) == pytest.approx(1700)
        # not needed in other conversions, and the setting does not change
        assert convert(1, 'm', 'cm', density=0.85) == pytest.approx(100)
        assert convert(1, 'm3', 'kg') == pytest.approx(997)
        assert unyts.get_density().value == pytest.approx(0.997)
    finally:
        set_density(before)


@pytest.mark.parametrize('density', [0, -1, float('nan'), float('inf'), 'water', '850 psi', [0.85]])
def test_density_for_one_conversion_must_be_valid(density):
    with pytest.raises(ValueError):
        convert(1, 'm3', 'kg', density=density)
