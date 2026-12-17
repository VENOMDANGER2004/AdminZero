# Onboarding Document Agent: Team Playbook

## What it does

Reads a merchant's sign-up form (a photo or typed text), with the menu or price list on it, into structured fields. Then it checks every detail before the merchant is queued for account setup.

## The workflow it replaces

**Before:** someone types each paper form into the CRM, and mistakes in GSTINs, PIN codes and phone numbers are found weeks later.

**After:** upload the photo, correct anything the checks flag, submit. A wrong GSTIN or a duplicate merchant cannot be submitted.

## How to use it

1. Open **Onboarding Document** on the AdminZero site.
2. Pick a sample form or upload a photo (PNG, JPEG or WEBP, under 3 MB).
3. Select **Read and check**.
4. Correct any field that the checks flag, in the boxes on the right.
5. Select **Submit for account setup**. The checks run again on what you submitted. With no failed checks, the merchant is queued; otherwise the form is blocked.

## What it checks

| Check | Fails when | Warns when |
|---|---|---|
| Required details | Business name, owner, phone, city or PIN code is missing | |
| Mobile number | Not 10 digits starting with 6–9 (a +91 prefix is fine) | |
| Email | Not a complete address | Missing |
| PIN code matches city | Not 6 digits, or the PIN belongs to another city | |
| City supported | | The city is not one of the cities we serve yet |
| GSTIN | Wrong format, wrong check character, or state code differs from the city's state | Missing (fine only if the business is not GST-registered) |
| FSSAI licence | A food business (bakery, cafe, grocery, restaurant) has no valid 14-digit FSSAI number | |
| Category | | Not one of our categories |
| Menu / price list | An item has no price, a price of zero, or a price over ₹50,000 | An item is listed twice, or no items were found |
| Not already a merchant | The same business name already exists in the same city | A similar name exists in another city (maybe a new branch) |

### The GSTIN check, in brief

A GSTIN has 15 characters: 2-digit state code, 10-character PAN, entity number, a `Z`, and a check character. The check character is computed from the first 14 with the official mod-36 method. For example, in `27AAPFU0939F1ZV`, `27` is Maharashtra and `V` is the correct check character.

## How it works

1. **Read:** with a photo and an LLM, a vision model copies the form into fields and items. It is told to copy, not to correct. With no LLM, simple rules read the form's text instead ("Label: value" lines). The samples come with their text, so they work without an LLM; an uploaded photo needs the vision LLM. Through the API you can send text yourself (`text` in `POST /api/agents/onboarding-agent/extract`).
2. **Validate:** plain code runs every check above. The LLM is never asked whether a detail is correct.
3. **Submit:** the checks run again on the final fields. If none fail, the merchant gets a draft ID such as `NEW-82A1C1` and waits in the setup queue. This demo creates no real accounts.

**Tested with a real LLM** (`gemini-2.5-flash` vision, 17 Dec 2026): the clean form was read with every field correct and queued. The form with mistakes was read as written, and the checks caught all four planted errors: phone, email, PIN code, GSTIN.
