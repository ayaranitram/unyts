package com.unyts.app.viewmodel

import com.unyts.app.model.ConversionRecord
import com.unyts.app.model.formatResult
import com.unyts.app.model.parseNumber
import org.junit.Assert.*
import org.junit.Test
import java.util.Locale

/**
 * JVM unit tests for pure logic inside [ConvertUiState] and the helper
 * functions of [ConvertViewModel] that do NOT require an Android context.
 *
 * The ViewModel's coroutine and JNI-dependent behaviour is covered by the
 * instrumented tests in [com.unyts.app.UnytsJNITest].
 */
class ConvertViewModelLogicTest {

    // ── formatResult ──────────────────────────────────────────────────────────

    @Test
    fun `whole number double formats without decimal point`() {
        val result = formatResult(42.0)
        assertEquals("42", result)
    }

    @Test
    fun `large whole number formats without decimal point`() {
        val result = formatResult(1_000_000.0)
        assertEquals("1000000", result)
    }

    @Test
    fun `fractional double formats to trimmed significant figures`() {
        val result = formatResult(0.33333333)
        // Should not end with trailing zeros or decimal point
        assertFalse("Trailing zero", result.endsWith("0"))
        assertFalse("Trailing dot",  result.endsWith("."))
    }

    @Test
    fun `very large double falls through to scientific notation`() {
        val result = formatResult(1.5e20)
        // Too large for integer path; should contain 'e' or 'E'
        assertTrue(result.contains('e', ignoreCase = true))
    }

    @Test
    fun `zeros of the exponent are kept`() {
        assertEquals("1e-10",  formatResult(1e-10))
        assertEquals("1e+20",  formatResult(1e20))
        assertEquals("1.5e-20", formatResult(1.5e-20))
    }

    @Test
    fun `zeros of a number without decimals are kept`() {
        assertEquals("12345670", formatResult(12345670.4))
    }

    @Test
    fun `result has a decimal point in any region`() {
        val original = Locale.getDefault()
        try {
            Locale.setDefault(Locale("es", "AR"))
            assertEquals("3.28084", formatResult(3.28084))
            assertEquals(3.28084, parseNumber(formatResult(3.28084))!!, 1e-12)
            assertEquals(1.5, parseNumber("1,5")!!, 1e-12)
        } finally {
            Locale.setDefault(original)
        }
    }

    // ── parseNumber ───────────────────────────────────────────────────────────

    @Test
    fun `decimal comma is read only in the regions that use it`() {
        assertEquals(1.5,   parseNumber("1,5",  ',')!!, 1e-12)
        assertEquals(1.5,   parseNumber("1.5",  ',')!!, 1e-12)
        assertEquals(-40.5, parseNumber(" -40,5 ", ',')!!, 1e-12)
        assertEquals(1e-10, parseNumber("1e-10", ',')!!, 1e-20)
        assertNull(parseNumber("1,234",   '.'))
        assertNull(parseNumber("1.234,5", ','))
        assertNull(parseNumber("1,234,5", ','))
        assertNull(parseNumber("",        ','))
        assertNull(parseNumber("abc",     '.'))
    }

    // ── ConversionRecord construction ─────────────────────────────────────────

    @Test
    fun `ConversionRecord stores all fields`() {
        val rec = ConversionRecord(
            id        = 1L,
            fromValue = 1.0,
            fromUnit  = "m",
            toValue   = 3.28084,
            toUnit    = "ft",
        )
        assertEquals(1L,      rec.id)
        assertEquals("m",     rec.fromUnit)
        assertEquals("ft",    rec.toUnit)
        assertEquals(1.0,     rec.fromValue, 1e-9)
        assertEquals(3.28084, rec.toValue,   1e-4)
    }

    @Test
    fun `ConversionRecord default id is non-zero`() {
        val rec = ConversionRecord(fromValue = 1.0, fromUnit = "m", toValue = 3.28, toUnit = "ft")
        assertTrue(rec.id > 0L)
    }

    // ── ConvertUiState ────────────────────────────────────────────────────────

    @Test
    fun `initial state has empty fields`() {
        val state = ConvertUiState()
        assertEquals("", state.fromUnit)
        assertEquals("", state.toUnit)
        assertEquals("", state.errorMessage)
        assertTrue(state.history.isEmpty())
        assertFalse(state.isLoading)
    }

    @Test
    fun `copy with error clears toValue`() {
        val state = ConvertUiState(fromUnit = "m", toUnit = "ft")
            .copy(toValue = "", errorMessage = "No path")
        assertEquals("", state.toValue)
        assertEquals("No path", state.errorMessage)
    }

    @Test
    fun `history is prepended and capped at 50`() {
        var history = emptyList<ConversionRecord>()
        repeat(55) { i ->
            val rec = ConversionRecord(
                id        = i.toLong(),
                fromValue = i.toDouble(),
                fromUnit  = "m",
                toValue   = i.toDouble() * 3.28,
                toUnit    = "ft",
            )
            history = (listOf(rec) + history).take(50)
        }
        assertEquals(50, history.size)
        // Most recently added should be at index 0.
        assertEquals(54L, history[0].id)
    }

    // ── Swap logic ────────────────────────────────────────────────────────────

    @Test
    fun `swap exchanges units and values`() {
        val before = ConvertUiState(
            fromUnit = "m",  fromValue = "1",
            toUnit   = "ft", toValue   = "3.28",
        )
        val after = before.swapped()
        assertEquals("ft", after.fromUnit)
        assertEquals("m",  after.toUnit)
        assertEquals("3.28", after.fromValue)
        assertEquals("1",    after.toValue)
    }

    @Test
    fun `swap without a result keeps the value`() {
        val after = ConvertUiState(fromUnit = "m", fromValue = "1", toUnit = "ft").swapped()
        assertEquals("ft", after.fromUnit)
        assertEquals("1",  after.fromValue)
        assertEquals("",   after.toValue)
    }

    @Test
    fun `result belongs only to the same input`() {
        val state = ConvertUiState(fromUnit = "m", fromValue = "1", toUnit = "ft")
        assertTrue(state.copy(toValue = "3.28").hasSameInput(state))
        assertFalse(state.copy(toUnit = "in").hasSameInput(state))
        assertFalse(state.copy(fromValue = "2").hasSameInput(state))
        assertFalse(state.copy(density = 0.85).hasSameInput(state))
    }
}
