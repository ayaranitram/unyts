// unyts/parser.cpp — full compound-unit expression parser (Phase 4).
//
// Handles expressions of the form:
//   "m"          → [{m, +1}]
//   "m/s"        → [{m, +1}, {s, -1}]
//   "kg*m/s^2"   → [{kg, +1}, {m, +1}, {s, -2}]
//   "ft^3/day"   → [{ft, +3}, {day, -1}]
//   "bbl/day"    → [{bbl, +1}, {day, -1}]
//
// Grammar (simplified, no parentheses):
//   expr  := token ( ('*'|'/') token )*
//   token := name ('^' integer)?
//   name  := any non-operator, non-whitespace characters
//
// Every '/' applies only to the next token, as in Python and in the Python
// engine: "stb/day/psi" is stb per day and per psi, and "kg/m*h" is (kg/m)*h.

#include "unyts/parser.hpp"
#include "unyts/aliases.hpp"

#include <algorithm>
#include <cctype>
#include <stdexcept>
#include <string>

namespace unyts {

// ─── is_compound ─────────────────────────────────────────────────────────────

bool is_compound(const std::string& unit_str) {
    for (char c : unit_str)
        if (c == '*' || c == '/' || c == '^') return true;
    return false;
}

// ─── normalize_unit_string ───────────────────────────────────────────────────

std::string normalize_unit_string(const std::string& unit_str) {
    // Strip whitespace
    std::string stripped;
    stripped.reserve(unit_str.size());
    for (char c : unit_str)
        if (!std::isspace(static_cast<unsigned char>(c))) stripped += c;

    // Look up in alias registry for canonical name
    auto& reg = global_alias_registry();
    auto  canon = reg.canonical(stripped);
    return canon ? *canon : stripped;
}

// ─── parse_unit ──────────────────────────────────────────────────────────────

std::vector<UnitToken> parse_unit(const std::string& unit_str) {
    if (unit_str.empty()) return {};

    std::vector<UnitToken> result;
    bool in_denom = false;   // true if the operator before the token is '/'
    size_t i = 0;
    const size_t n = unit_str.size();

    while (i <= n) {
        // Collect characters until the next '*', '/', or end-of-string
        size_t j = i;
        while (j < n && unit_str[j] != '*' && unit_str[j] != '/') ++j;

        // Build the segment without the whitespace around it; names like
        // "fl oz" keep the space inside
        size_t first = i, last = j;
        while (first < last && std::isspace(static_cast<unsigned char>(unit_str[first]))) ++first;
        while (last > first && std::isspace(static_cast<unsigned char>(unit_str[last - 1]))) --last;
        const std::string seg = unit_str.substr(first, last - first);

        if (!seg.empty()) {
            // Split on '^'
            int         exp_mag   = 1;
            std::string unit_name = seg;
            size_t      caret     = seg.find('^');
            if (caret != std::string::npos) {
                unit_name = seg.substr(0, caret);
                const std::string exp_str = seg.substr(caret + 1);
                if (exp_str.empty()) return {};   // "m^" is malformed
                try {
                    exp_mag = std::stoi(exp_str);
                } catch (...) {
                    return {};                    // non-integer exponent
                }
                if (exp_mag <= 0 || exp_mag > 20) return {};  // sanity cap
            }

            if (unit_name.empty()) return {};

            int final_exp = in_denom ? -exp_mag : exp_mag;
            result.push_back({std::move(unit_name), final_exp});
        }

        // Advance past the operator
        if (j < n) in_denom = unit_str[j] == '/';
        i = j + 1;
    }

    return result;
}

} // namespace unyts
