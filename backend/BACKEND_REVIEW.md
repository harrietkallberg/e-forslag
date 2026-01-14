# Backend Architecture Review

## Executive Summary

The backend is generally well-structured with a clear separation of concerns, but there are **critical bugs** and **inconsistencies** that need immediate attention, plus opportunities for refactoring.

---

## 🔴 Critical Issues

### 1. **Broken Import in `gbg_fetch.py`**
**Location:** `backend/src/gbg_fetch.py:3`
- **Problem:** Imports `calculate_progress_num` which doesn't exist
- **Impact:** Code will fail with `ImportError` if `fetch_goteborg_unified()` is called
- **Fix:** Change import to `calculate_derived_fields`

### 2. **Logic Bug in `calculate_derived_fields()`**
**Location:** `backend/src/helpers.py:119`
- **Problem:** Returns `decision_text` (original) instead of standardized `decision` for categorized decisions
- **Impact:** Categorized decisions won't get standardized strings ('Approved', 'Denied', etc.)
- **Fix:** Return `decision` variable (standardized) when categorized, `decision_text` when uncategorized

### 3. **Unused Function: `fetch_goteborg_unified()`**
**Location:** `backend/src/gbg_fetch.py:20`
- **Problem:** Function exists but is never called; `fetch.py` uses `fetch_goteborg()` instead
- **Impact:** Code duplication and inconsistency
- **Fix:** Either use `fetch_goteborg_unified()` in `fetch.py` or remove it

---

## ⚠️ Issues & Inconsistencies

### 4. **Inconsistent Göteborg Fetching**
- `fetch.py` imports `fetch_goteborg()` (raw data, no processing)
- `fetch_goteborg_unified()` exists but isn't used (processes data, calculates progress_num/decision)
- **Impact:** Göteborg data may not have `progress_num`/`decision` calculated before normalization
- **Recommendation:** Use `fetch_goteborg_unified()` in `fetch.py` for consistency with URL-based fetching

### 5. **Commented-Out Code in `fetch.py`**
**Location:** `backend/fetch.py:81-87`
- Göteborg fetching is commented out
- **Recommendation:** Either remove or document why it's disabled

### 6. **Hardcoded Municipality List**
**Location:** `backend/fetch.py:90`
- Only fetches `['orust']` - should use `list_municipalities()` from `url_fetch.py`
- **Recommendation:** Use dynamic listing for all municipalities

### 7. **Inconsistent Municipality Code Naming**
- `fetch.py` uses `'gbg'` for Göteborg (line 82, commented)
- `gbg_fetch.py` uses `'goteborg'` (line 49)
- `unique_decisions.json` uses `'goteborg'` (lowercase)
- **Impact:** Potential mismatches in categorization
- **Recommendation:** Standardize on `'goteborg'` everywhere

---

## 📋 Code Quality Observations

### Positive Aspects ✅
1. **Good separation of concerns:**
   - `url_fetch.py` - URL-based fetching
   - `gbg_fetch.py` - Göteborg API fetching
   - `normalize.py` - Unified normalization
   - `helpers.py` - Shared utilities

2. **Unified normalization:** `normalize_for_db()` handles both sources well

3. **Municipality-specific categorization:** Uses `unique_decisions.json` for dynamic categorization

4. **Error handling:** Good logging and error handling in `url_fetch.py`

### Areas for Improvement 🔧

1. **Function naming inconsistency:**
   - `fetch_goteborg()` vs `fetch_goteborg_unified()`
   - Should have clear naming convention

2. **Missing type hints:** Some functions lack return type hints

3. **Duplicate logic:** Active/archived splitting exists in both `url_fetch.py` and `gbg_fetch.py`

---

## 🔄 Refactoring Recommendations

### Option A: Unify Fetching Interface (Recommended)

Create a unified interface that both fetch modules implement:

```python
# In a new file: src/fetch_base.py or add to helpers.py
from typing import Protocol

class MunicipalityFetcher(Protocol):
    def fetch(self, municipality_code: str, **kwargs) -> List[Dict]:
        """Fetch all proposals for a municipality, returning normalized dicts with progress_num/decision"""
        ...
```

Then:
- `fetch_municipality()` becomes the URL-based implementation
- `fetch_goteborg_unified()` becomes the Göteborg implementation
- Both return the same structure: `List[Dict]` with `progress_num`, `decision`, `voting_active`

**Benefits:**
- Single interface for `fetch.py` to use
- Easier to add new municipality types
- Consistent return format

### Option B: Keep Separate, Fix Inconsistencies (Simpler)

1. Fix the bugs (#1, #2)
2. Use `fetch_goteborg_unified()` in `fetch.py`
3. Standardize municipality codes
4. Use `list_municipalities()` in `fetch.py`

**Benefits:**
- Minimal changes
- Quick to implement
- Maintains current structure

---

## 🗑️ Leftover Code Check

### Potentially Unused:
- `fetch_goteborg()` - Only used by analysis scripts (`analyze_decisions.py`, `inspect_gbg_api.py`), not by main `fetch.py`
  - **Recommendation:** Keep it for analysis scripts, but rename to `fetch_goteborg_raw()` for clarity

### Clean Code:
- No obvious dead code found
- All files appear to serve a purpose

---

## 📝 Specific Fixes Needed

### Priority 1 (Critical Bugs):
1. Fix import in `gbg_fetch.py:3`
2. Fix return value in `helpers.py:119`
3. Use `fetch_goteborg_unified()` in `fetch.py` or remove it

### Priority 2 (Consistency):
4. Standardize municipality code to `'goteborg'` everywhere
5. Use `list_municipalities()` in `fetch.py` instead of hardcoded list
6. Uncomment or remove Göteborg fetching code in `fetch.py`

### Priority 3 (Refactoring):
7. Consider unified fetching interface (Option A above)
8. Add comprehensive type hints
9. Extract active/archived splitting logic to shared helper

---

## 🎯 Recommended Action Plan

1. **Immediate:** Fix critical bugs (#1, #2, #3)
2. **Short-term:** Standardize municipality codes and use dynamic listing
3. **Medium-term:** Consider unified fetching interface if adding more municipality types

---

## File Dependency Graph

```
fetch.py
├── src/normalize.py (normalize_for_db)
├── src/gbg_fetch.py (fetch_goteborg) ❌ Should use fetch_goteborg_unified
└── src/url_fetch.py (fetch_municipality)

src/gbg_fetch.py
├── src/helpers.py (calculate_progress_num) ❌ Wrong import
└── requests

src/url_fetch.py
├── src/helpers.py (calculate_derived_fields) ✅
└── BeautifulSoup

src/normalize.py
└── src/helpers.py (to_int, to_ts) ✅

src/helpers.py
└── unique_decisions.json (via _load_unique_decisions)
```

---

## Testing Recommendations

After fixes, test:
1. Göteborg fetching with `fetch_goteborg_unified()`
2. URL-based fetching still works
3. Normalization produces correct `decision` values (standardized strings)
4. Municipality codes are consistent across all files

