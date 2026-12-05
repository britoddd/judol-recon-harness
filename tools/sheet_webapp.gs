/**
 * harness.gs: the judol harness's part of the team sheet web app. It sits NEXT TO the scraper's Code.gs in the
 * same Apps Script project and reuses its SECRET, NAMES, tab_(), norm_() and json_().
 *
 * Setup:
 *  1. In the sheet: Extensions -> Apps Script -> "+" -> Script, name it "harness", paste this file.
 *  2. In Code.gs add ONE line at the top of each handler, right after its token check:
 *       doGet:   if (e.parameter.action === "rows") return harnessRows_();
 *       doPost:  if (body.action === "update") return harnessUpdate_(body);
 *     Requests from the scraper carry no "action", so they keep working exactly as before.
 *  3. Deploy -> Manage deployments -> Edit (pencil) -> Version: New version -> Deploy. The /exec URL stays the same.
 *  4. secrets.env: SHEET_URL = that /exec URL, SHEET_TOKEN = the scraper's SECRET, TEAM_MEMBER = your name.
 *
 * GET  ?token=..&action=rows -> {ok, header, rows}  ("Judol" tab, display values)
 * POST {token, action:"update", domain, set:{column: value}, expect:{column: old value}, create}
 *      Sent only after a human approved the change in the harness. A cell that changed since it was shown
 *      (a teammate or the scraper edited it) is a conflict: nothing is written.
 */
const HARNESS_EDITABLE = ["Category", "Hacked site", "WhatsApp", "Telegram", "Banks / e-wallets", "Status", "Checked by",
                          "Notes", "Confidence", "Same operator as"];

function harnessRows_() {
  const v = tab_("judol").getDataRange().getDisplayValues();
  return json_({ok: true, header: v[0], rows: v.slice(1)});
}

function harnessUpdate_(b) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const sh = tab_("judol");
    const v = sh.getDataRange().getDisplayValues(), h = v[0];
    const dom = norm_(b.domain || "");
    if (!dom) return json_({ok: false, error: "no domain"});
    for (const k of Object.keys(b.set || {})) {
      if (HARNESS_EDITABLE.indexOf(k) < 0 || h.indexOf(k) < 0) return json_({ok: false, error: "column not editable: " + k});
    }
    const di = h.indexOf("Domain");
    let r = v.findIndex((row, i) => i > 0 && norm_(row[di]) === dom);
    if (r < 0) {
      if (!b.create) return json_({ok: false, error: "domain not in sheet: " + dom});
      sh.appendRow(h.map(c => c === "Domain" ? dom : c === "URL" ? "https://" + dom + "/" :
                             c === "Found at (WIB)" ? new Date() : c === "Found via" ? "harness" :
                             c === "Status" ? "To check" : ""));
      r = sh.getLastRow() - 1;
      const rule = SpreadsheetApp.newDataValidation().requireValueInList(STATUS, true).build();
      sh.getRange(r + 1, STATUS_COL).setDataValidation(rule);
    } else {
      const conflicts = [];
      for (const [k, old] of Object.entries(b.expect || {})) {
        const i = h.indexOf(k);
        if (i >= 0 && v[r][i] !== old) conflicts.push({column: k, now: v[r][i], expected: old});
      }
      if (conflicts.length) return json_({ok: false, error: "conflict", conflicts: conflicts});
    }
    for (const [k, val] of Object.entries(b.set)) sh.getRange(r + 1, h.indexOf(k) + 1).setValue(val);
    return json_({ok: true, row: r + 1});
  } finally {
    lock.releaseLock();
  }
}
