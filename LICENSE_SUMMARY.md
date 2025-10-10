# License Compliance Summary

## Package Licensing Overview

This document provides a clear summary of the licensing structure for this textual-image enhancement package.

### Your Package License
**MIT License** - Copyright (c) 2024 Rolv Erlend Bredesen (@rolveb)

### Key Legal Points

1. **Primary Author Rights**: You (rolveb) can void AGPL restrictions for this package
2. **Dependency Licenses**: All analyzed and documented
3. **GPL Flexibility**: Can be fully voided if upstream agrees

## Dependency License Analysis

| Dependency | License | Status | Notes |
|------------|---------|--------|-------|
| **textual-image** | LGPL-3.0 | ⚠️ Copyleft | Can be voided by upstream author |
| **Textual** | MIT | ✅ Compatible | No restrictions |
| **Rich** | MIT | ✅ Compatible | No restrictions |
| **Pillow** | MIT-CMU | ✅ Compatible | No restrictions |

## Legal Compliance Status

### Current Implementation: ✅ COMPLIANT

Your package uses textual-image as a **library dependency** (not copying/modifying source code), which is permitted under LGPL-3.0. Your MIT-licensed code can legally depend on LGPL-3.0 libraries.

### Files Created for Compliance

1. **LICENSE** - MIT License for your package
2. **NOTICE** - Third-party attribution and GPL voiding clause
3. **CREDITS.md** - Comprehensive credits to all contributors and dependencies
4. **LICENSE_SUMMARY.md** - This file

## GPL Voiding Potential

### Current State
- Your code: MIT (you can void any AGPL you might have)
- textual-image dependency: LGPL-3.0

### Ideal State (if upstream agrees)
- Your code: MIT
- textual-image: MIT or more permissive
- Result: Fully MIT-licensed package with no copyleft restrictions

## How to Proceed

### Option 1: Keep Current Setup (Legally Safe)
- Your MIT code depends on LGPL-3.0 library
- Fully compliant with all licenses
- No action needed

### Option 2: Contact Upstream for License Flexibility
- Reach out to Simon Hayessen (@lnqs)
- Discuss potential for dual-licensing or MIT relicensing
- If successful, update NOTICE and LICENSE_SUMMARY

### Option 3: Fork and Reimplement (Maximum Control)
- Create clean-room implementation
- No LGPL dependency
- Full MIT licensing throughout
- Most effort but complete control

## Recommendation

**For Community Sharing**: Current setup is legally compliant and ready to share. The NOTICE file clearly documents the LGPL dependency and your ability to void GPL restrictions.

**For Future Flexibility**: Consider reaching out to the textual-image author about dual-licensing or more permissive licensing. Many open-source authors are open to this, especially for community-driven enhancements.

## Questions?

If you have any legal questions about this licensing structure:
1. Consult the NOTICE file for dependency details
2. Review the CREDITS.md for contributor information
3. Consider consulting with a lawyer specializing in open-source licensing

---

**Last Updated**: 2025-10-10
**Author**: Rolv Erlend Bredesen (@rolveb)
**AI Assistant**: Claude Sonnet (Anthropic)