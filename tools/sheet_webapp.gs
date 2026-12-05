/**
 * Team progress sheet bridge for the judol harness. Paste into the sheet: Extensions -> Apps Script.
 * Deploy -> New deployment -> Web app, Execute as: Me, Who has access: Anyone. Put the /exec URL in SHEET_URL
 * and the token below in SHEET_TOKEN (secrets.env). The token is the only lock: keep both out of git.
 *
 * GET  ?token=..              -> {header, rows}  (sheet "Judol", display values)
 * POST {token, domain, set:{column: value}, expect:{column: old value}, create}
 *      Writes only after a human approved it in the harness. A cell that changed since it was shown
 *      (a teammate edited it) is a conflict: nothing is written.
 */
const TOKEN = "CHANGE-ME-long-random-string";
const SHEET = "Judol";
const EDITABLE = ["Category", "Hacked site", "WhatsApp", "Telegram", "Banks / e-wallets", "Status", "Checked by", "Notes",
                  "Confidence", "Same operator as"];

function out(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

function doGet(e) {
  if (e.parameter.token !== TOKEN) return out({error: "bad token"});
  const v = SpreadsheetApp.getActive().getSheetByName(SHEET).getDataRange().getDisplayValues();
  return out({header: v[0], rows: v.slice(1)});
}

function doPost(e) {
  const b = JSON.parse(e.postData.contents);
  if (b.token !== TOKEN) return out({error: "bad token"});
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const sh = SpreadsheetApp.getActive().getSheetByName(SHEET);
    const v = sh.getDataRange().getDisplayValues(), h = v[0];
    const dom = String(b.domain || "").trim().toLowerCase();
    if (!dom) return out({error: "no domain"});
    for (const k of Object.keys(b.set || {})) {
      if (EDITABLE.indexOf(k) < 0 || h.indexOf(k) < 0) return out({error: "column not editable: " + k});
    }
    const di = h.indexOf("Domain");
    let r = v.findIndex((row, i) => i > 0 && String(row[di]).trim().toLowerCase() === dom);
    if (r < 0) {
      if (!b.create) return out({error: "domain not in sheet: " + dom});
      sh.appendRow(h.map(c => c === "Domain" ? dom : c === "URL" ? "https://" + dom + "/" :
                             c === "Found at (WIB)" ? new Date() : c === "Found via" ? "harness" : ""));
      r = sh.getLastRow() - 1;
    } else {
      const conflicts = [];
      for (const [k, old] of Object.entries(b.expect || {})) {
        const i = h.indexOf(k);
        if (i >= 0 && v[r][i] !== old) conflicts.push({column: k, now: v[r][i], expected: old});
      }
      if (conflicts.length) return out({error: "conflict", conflicts: conflicts});
    }
    for (const [k, val] of Object.entries(b.set)) sh.getRange(r + 1, h.indexOf(k) + 1).setValue(val);
    return out({ok: true, row: r + 1});
  } finally {
    lock.releaseLock();
  }
}
