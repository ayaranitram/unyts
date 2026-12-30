package com.unyts.app.model

import java.text.DecimalFormatSymbols
import java.util.Locale

/**
 * Write a result with up to 8 significant figures, always with a decimal point
 * so that it can be read again by [parseNumber] in any region.
 */
fun formatResult(value: Double): String {
    if (value % 1.0 == 0.0 && kotlin.math.abs(value) < 1e15) return value.toLong().toString()
    val text     = String.format(Locale.US, "%.8g", value)
    val mantissa = text.substringBefore('e')
    if ('.' !in mantissa) return text
    // Only the zeros of the mantissa can be removed, not the ones of the exponent.
    return mantissa.trimEnd('0').trimEnd('.') + text.substring(mantissa.length)
}

/**
 * Read a number typed by the user, or return null if it is not valid. The decimal
 * separator is a point or the one of the user's region: "1,5" is 1.5 if the region
 * uses the decimal comma, and it is not valid in other regions, where it could be
 * a separator of thousands.
 */
fun parseNumber(
    text: String,
    separator: Char = DecimalFormatSymbols.getInstance().decimalSeparator,
): Double? {
    val trimmed = text.trim()
    return if ('.' in trimmed) trimmed.toDoubleOrNull()
    else trimmed.replace(separator, '.').toDoubleOrNull()
}
