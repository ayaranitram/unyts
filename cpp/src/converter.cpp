// unyts/converter.cpp — high-level convert / convertible API (Phase 1 stub).

#include "unyts/converter.hpp"
#include "unyts/aliases.hpp"
#include "unyts/database.hpp"
#include "unyts/graph.hpp"
#include "unyts/parser.hpp"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstddef>
#include <vector>

namespace unyts {

// ─── Timeout configuration ────────────────────────────────────────────────────
static int g_timeout_ms = 5000;

void set_search_timeout_ms(int ms) { g_timeout_ms = ms; }
int  get_search_timeout_ms()       { return g_timeout_ms; }

// ─── Internal helpers ────────────────────────────────────────────────────────

static std::string resolve_name(const std::string& unit) {
    // 1. exact alias registry lookup
    std::string canonical = normalize_unit(unit);
    if (global_graph().has_node(canonical)) return canonical;

    // 2. lowercase fallback through alias registry
    //    Only use when the registry explicitly maps to a *different* canonical
    //    (avoids mistakenly returning a direct node like msm3 for MSM3)
    std::string lower = unit;
    std::transform(lower.begin(), lower.end(), lower.begin(),
                   [](unsigned char c){ return std::tolower(c); });
    if (lower != unit) {
        std::string lower_canon = normalize_unit(lower);
        if (lower_canon != lower && global_graph().has_node(lower_canon)) return lower_canon;
    }

    // 3. case-insensitive linear scan over all graph node names.
    //    Only resolve if exactly ONE node matches (avoids ambiguous matches
    //    like Msm3 vs msm3 where prefix case is significant).
    {
        std::string found;
        int matches = 0;
        for (const auto& name : global_graph().list_nodes()) {
            std::string n_lower = name;
            std::transform(n_lower.begin(), n_lower.end(), n_lower.begin(),
                           [](unsigned char c){ return std::tolower(c); });
            if (n_lower == lower) {
                if (++matches > 1) { found.clear(); break; }
                found = name;
            }
        }
        if (!found.empty()) return found;
    }

    return unit; // not found; BFS will return nullopt
}

static const UNode* resolve_node(const std::string& unit) {
    std::string name = resolve_name(unit);
    return global_graph().get_node(name);
}

// ─── Compound-unit conversion fallback ──────────────────────────────────────
// Two-pass strategy (mirrors Python's behaviour):
//   Pass 1 — positional: try token[i] ↔ token[i] for every i.  If all pairs
//             match this is the preferred result (safe for same-dimension ratios
//             like scf/stb → sm3/sm3 where cross-pairing would be wrong).
//   Pass 2 — greedy best-fit: for each from-token, try every unmatched to-token
//             in order, requiring matching exponents.  Only runs when positional
//             fails (e.g. l/Pa/hr → sm3/day/psi, where Pa≠day positionally).
// Exponent pre-filter is applied in both passes: only tokens with matching
// exponents can be paired, preventing numerator↔denominator cross-matching.

static std::optional<ConversionResult> convert_direct(
        double value, const std::string& from_unit, const std::string& to_unit);

static std::optional<double> try_atom_factor(const UnitToken& ft,
                                              const UnitToken& tt)
{
    if (ft.exponent != tt.exponent) return std::nullopt;
    if (ft.name == tt.name) return 1.0;          // identical atom

    auto atom1 = convert_direct(1.0, ft.name, tt.name);
    if (!atom1) return std::nullopt;

    // Use the slope (differential) of the conversion rather than the absolute
    // value at 1.  For purely multiplicative conversions f(0)=0 so this is
    // a no-op.  For affine conversions (gauge pressure: psig→kPa adds ~101 kPa;
    // temperature: °C→K adds 273.15) the offset is subtracted so that compound
    // ratio units (e.g. psig/ft → kPa/m) use the correct gradient, not the
    // offset-inflated absolute value (355 kPa/m instead of 22.62 kPa/m).
    double f = atom1->value;
    auto atom0 = convert_direct(0.0, ft.name, tt.name);
    if (atom0) f -= atom0->value;   // slope = f(1) - f(0)

    const int exp = ft.exponent;
    if      (exp ==  1) return f;
    else if (exp == -1) return 1.0 / f;
    else                return std::pow(f, static_cast<double>(exp));
}

/// Pair all the tokens of both units and return the factor between them.
static std::optional<double> match_tokens(const std::vector<UnitToken>& from_toks,
                                          const std::vector<UnitToken>& to_toks)
{
    if (from_toks.size() != to_toks.size()) return std::nullopt;

    const size_t n = from_toks.size();

    // ── Pass 1: positional (i → i) ──────────────────────────────────────────
    {
        double factor = 1.0;
        bool   ok     = true;
        for (size_t i = 0; i < n; ++i) {
            auto f = try_atom_factor(from_toks[i], to_toks[i]);
            if (!f) { ok = false; break; }
            factor *= *f;
        }
        if (ok) return factor;
    }

    // ── Pass 2: greedy best-fit (handles reordered tokens) ──────────────────
    std::vector<bool> used(n, false);
    double factor = 1.0;

    for (size_t i = 0; i < n; ++i) {
        bool matched = false;
        for (size_t j = 0; j < n; ++j) {
            if (used[j]) continue;
            auto f = try_atom_factor(from_toks[i], to_toks[j]);
            if (!f) continue;
            factor  *= *f;
            used[j]  = true;
            matched  = true;
            break;
        }
        if (!matched) return std::nullopt;
    }
    return factor;
}

// ─── Fluid ounce and weight ounce ────────────────────────────────────────────

/// Return true for the names used both for the weight ounce and the fluid ounce.
/// They are the weight ounce in the graph, the two units are not linked because
/// that would convert any volume to weight with a wrong density.
static bool is_uncertain_ounce(const std::string& unit) {
    std::string lower = unit;
    std::transform(lower.begin(), lower.end(), lower.begin(),
                   [](unsigned char c){ return std::tolower(c); });
    return lower == "oz" || lower == "ozs" || lower == "ounce" || lower == "ounces";
}

// ─── Conversion of units with the same dimension ─────────────────────────────

static std::optional<Path> find_path(const std::string& from_unit,
                                     const std::string& to_unit) {
    const UNode* src = resolve_node(from_unit);
    const UNode* dst = resolve_node(to_unit);
    if (!src || !dst) return std::nullopt;
    if (*src == *dst) return Path{*src};
    return hybrid_BFS(global_graph(), *src, *dst, make_deadline(g_timeout_ms));
}

/// Convert without using the density.
static std::optional<ConversionResult> convert_direct(double value,
                                                      const std::string& from_unit,
                                                      const std::string& to_unit) {
    auto path = find_path(from_unit, to_unit);
    if (!path && is_uncertain_ounce(from_unit)) path = find_path("fluid ounce", to_unit);
    if (!path && is_uncertain_ounce(to_unit))   path = find_path(from_unit, "fluid ounce");
    if (path)
        return ConversionResult{apply_path(global_graph(), *path, value),
                                from_unit, to_unit, path->size() == 1};

    // Fall back to generic compound decomposition
    if (is_compound(from_unit) || is_compound(to_unit)) {
        auto from_toks = parse_unit(from_unit);
        auto to_toks   = parse_unit(to_unit);
        if (from_toks.empty() || to_toks.empty()) return std::nullopt;
        if (auto factor = match_tokens(from_toks, to_toks))
            return ConversionResult{value * *factor, from_unit, to_unit, false};
    }

    return std::nullopt;
}

// ─── Conversion between volume and weight, using the density ─────────────────

/// Return the factor from a volume to m3 or from a weight to kg, not for forces.
static std::optional<double> factor_to_base(const std::string& unit, const char* base) {
    if (is_uncertain_ounce(unit)) return std::nullopt;
    auto path = find_path(unit, base);
    if (!path) return std::nullopt;
    for (const UNode& node : *path)
        if (node.name == "kilogram force") return std::nullopt;
    return apply_path(global_graph(), *path, 1.0);
}

static std::optional<double> density_factor(const std::string& from_unit,
                                            const std::string& to_unit) {
    const double density = global_graph().density * 1000.0;   // g/cm3 to kg/m3
    if (auto volume = factor_to_base(from_unit, "cubic meter")) {
        if (auto weight = factor_to_base(to_unit, "kilogram"))
            return *volume * density / *weight;
    } else if (auto weight = factor_to_base(from_unit, "kilogram")) {
        if (auto to_volume = factor_to_base(to_unit, "cubic meter"))
            return *weight / density / *to_volume;
    }
    return std::nullopt;
}

/// Exchange one volume and one weight that are on the same side of both units,
/// like in m3/day to kg/day, and convert the other parts as usual.
static std::optional<ConversionResult> convert_with_density(
        double value, const std::string& from_unit, const std::string& to_unit) {
    const auto from_toks = parse_unit(from_unit);
    const auto to_toks   = parse_unit(to_unit);
    if (from_toks.size() != to_toks.size()) return std::nullopt;

    for (size_t i = 0; i < from_toks.size(); ++i) {
        for (size_t j = 0; j < to_toks.size(); ++j) {
            const int exp = from_toks[i].exponent;
            if (exp != to_toks[j].exponent || (exp != 1 && exp != -1)) continue;
            auto factor = density_factor(from_toks[i].name, to_toks[j].name);
            if (!factor) continue;
            auto from_rest = from_toks;
            auto to_rest   = to_toks;
            from_rest.erase(from_rest.begin() + static_cast<std::ptrdiff_t>(i));
            to_rest.erase(to_rest.begin() + static_cast<std::ptrdiff_t>(j));
            if (auto rest = match_tokens(from_rest, to_rest))
                return ConversionResult{value * (exp == 1 ? *factor : 1.0 / *factor) * *rest,
                                        from_unit, to_unit, false};
        }
    }
    return std::nullopt;
}

// ─── convert ─────────────────────────────────────────────────────────────────

std::optional<ConversionResult> convert(double value,
                                        const std::string& from_unit,
                                        const std::string& to_unit) {
    if (auto result = convert_direct(value, from_unit, to_unit)) return result;
    return convert_with_density(value, from_unit, to_unit);
}

// ─── convertible ─────────────────────────────────────────────────────────────

bool convertible(const std::string& from_unit, const std::string& to_unit) {
    return convert(1.0, from_unit, to_unit).has_value();
}

// ─── conversion_factor ───────────────────────────────────────────────────────

std::optional<double> conversion_factor(const std::string& from_unit,
                                        const std::string& to_unit) {
    auto one  = convert(1.0, from_unit, to_unit);
    auto two  = convert(2.0, from_unit, to_unit);
    auto zero = convert(0.0, from_unit, to_unit);
    if (!one || !two || !zero) return std::nullopt;
    // units with an offset or a formula, like degC to K, do not have a factor
    if (zero->value != 0.0 ||
        std::abs(two->value - 2.0 * one->value) > 1e-9 * std::abs(two->value))
        return std::nullopt;
    return one->value;
}

// ─── convertible_to ──────────────────────────────────────────────────────────

std::vector<std::string> convertible_to(const std::string& from_unit) {
    const UNode* src = resolve_node(from_unit);
    if (!src) return {};

    UDigraph& g = global_graph();
    std::vector<std::string> result;
    for (const auto& name : g.list_nodes()) {
        if (name == src->name) continue;
        const UNode* dst = g.get_node(name);
        if (!dst) continue;
        TimePoint dlm = make_deadline(g_timeout_ms);
        if (hybrid_BFS(g, *src, *dst, dlm)) result.push_back(name);
    }
    return result;
}

} // namespace unyts
