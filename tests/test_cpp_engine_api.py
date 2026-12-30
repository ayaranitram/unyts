"""Public Python API tests for the optional C++ conversion engine."""

import pytest

import unyts


cpp = pytest.importorskip('unyts_cpp_native', reason='optional C++ engine is not built')


@pytest.fixture
def restore_engine():
    original = unyts.get_engine()
    try:
        yield
    finally:
        unyts.set_engine(original)


def test_cpp_engine_converts_safe_scalar_values(restore_engine):
    unyts.set_engine('cpp')

    assert unyts.convert(1, 'km', 'm') == pytest.approx(1000.0)
    assert unyts.convert(1, 'kg', 'lb') == pytest.approx(2.2046226218487757)
    assert unyts.convertible('kg', 'lb') is True


def test_cpp_engine_preserves_python_only_conversion_features(restore_engine):
    unyts.set_engine('cpp')

    conversion = unyts.convert(None, 'km', 'm')
    assert callable(conversion)
    assert conversion(1) == pytest.approx(1000.0)

    python_result = unyts.convert(1, 'PSI', 'bar')
    unyts.set_engine('python')
    assert python_result == pytest.approx(unyts.convert(1, 'PSI', 'bar'))


@pytest.mark.parametrize('from_unit, to_unit', [
    ('kg/m*h', 'kg/m*s'), ('m/s*km', 'm/s*m'), ('kg/m/s*h', 'kg/m/s*s'), ('stb/day/psi', 'sm3/s/kPa'),
    ('lbf', 'N'), ('N', 'lbf'), ('lbf/ft', 'N/m'), ('fl oz/day', 'ml/day'),
    ('m3', 'kg'), ('kg/day', 'm3/day'), ('stb/day', 'lb/day'), ('fl oz', 'g'),
    ('oz', 'g'), ('oz', 'ml'), ('gal', 'oz'), ('oz/day', 'ml/day'),
    ('scf/stb', 'stb/scf'), ('kg/lb', 'lb/g'),
])
def test_native_engine_agrees_with_python(from_unit, to_unit):
    assert cpp.convert(3.0, from_unit, to_unit) == pytest.approx(unyts.convert(3.0, from_unit, to_unit), rel=2e-6)


def test_cpp_engine_uses_fvf_and_density(restore_engine):
    fvf, density = unyts.get_fvf(), unyts.get_density()
    try:
        unyts.set_fvf(2)
        unyts.set_density(0.8)
        unyts.set_engine('cpp')
        assert unyts.convert(1, 'rm3/day', 'sm3/day') == pytest.approx(0.5)
        assert unyts.convert(1, 'm3/day', 'kg/day') == pytest.approx(800)
    finally:
        unyts.set_fvf(fvf)
        unyts.set_density(density)


def test_native_engine_knows_all_the_volume_names():
    from unyts.dictionaries import dictionary
    different = []
    for name in dictionary['Volume']:
        native = cpp.convert(1.0, name, 'm3')
        if native is None or native != pytest.approx(unyts.convert(1.0, name, 'm3'), rel=2e-6):
            different.append((name, native))
    assert different == []


def test_cpp_engine_uses_the_density_of_the_conversion(restore_engine):
    unyts.set_engine('cpp')
    setting = unyts.get_density().value
    assert unyts.convert(1, 'm3', 'kg', density=0.85) == pytest.approx(850)
    assert unyts.convert(1, 'fl oz', 'g', density=0.85) == pytest.approx(25.13748722)
    assert unyts.convert(1, 'm3', 'kg') == pytest.approx(1000 * setting)
