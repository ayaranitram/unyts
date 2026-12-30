import Foundation

/// Read a number typed by the user, or return nil if it is not valid. The decimal
/// separator is a point or the one of the user's region: "1,5" is 1.5 if the region
/// uses the decimal comma, and it is not valid in other regions, where it could be
/// a separator of thousands.
func parseNumber(_ text: String, separator: String = Locale.current.decimalSeparator ?? ".") -> Double? {
    let trimmed = text.trimmingCharacters(in: .whitespaces)
    if trimmed.contains(".") { return Double(trimmed) }
    return Double(trimmed.replacingOccurrences(of: separator, with: "."))
}
