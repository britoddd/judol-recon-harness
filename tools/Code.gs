/**
 * Team sheet web app: the scraper and the judol harness share this one deployment.
 *
 * Install: Extensions -> Apps Script, replace Code.gs with this file (delete a separate harness.gs if you added one),
 * put the real secret in SECRET below, then Deploy -> Manage deployments -> Edit -> Version: New version -> Deploy.
 * The /exec URL stays the same, so the scraper needs no change.
 * Harness secrets.env: SHEET_URL = the /exec URL, SHEET_TOKEN = SECRET, TEAM_MEMBER = your name.
 *
 * Keep the real SECRET only in the Apps Script editor. This repo copy holds a placeholder: never commit the real one.
 *
 * Requests:
 *   Scraper  GET  ?token=..                       -> {ok, pending}  manually added domains not checked yet
 *   Scraper  POST {token, judol, run, manual_results} -> {ok, added}
 *   Harness  GET  ?token=..&action=rows           -> {ok, header, rows}  "Judol" tab, display values
 *   Harness  POST {token, action:"update", domain, set, expect, create}
 *            Sent only after a human approved the change in the harness. A cell that changed since it was shown
 *            (the scraper or a teammate edited it) is a conflict: nothing is written.
 */
const SECRET = "PASTE-YOUR-SECRET-HERE";

const NAMES = { judol: "Judol", manual: "Add manually", runs: "Runs" };
const HEADERS = {
  judol: ["Found at (WIB)", "Domain", "URL", "Category", "Score", "Hacked site", "WhatsApp",
          "Telegram", "Phone numbers", "Banks / e-wallets", "Page title", "Found via",
          "Status", "Checked by", "Notes", "Confidence", "Same operator as", "Submitted at (WIB)"],
  manual: ["Domain", "Added by", "Scraper result", "Score", "Checked at (WIB)"],
  runs: ["Run at (WIB)", "Sites checked", "New judol", "Total judol domains", "All labels"],
};
const STATUS = ["To check", "Confirmed judol", "Not judol", "Reported", "Taken down"];
const STATUS_COL = 13;
// columns the harness may change; everything else stays the scraper's
const HARNESS_EDITABLE = ["Category", "Hacked site", "WhatsApp", "Telegram", "Banks / e-wallets", "Status", "Checked by",
                          "Notes", "Confidence", "Same operator as", "Submitted at (WIB)"];

function tab_(key) {
  const ss = SpreadsheetApp.getActive();
  let sh = ss.getSheetByName(NAMES[key]);
  if (!sh) {
    sh = ss.insertSheet(NAMES[key]);
    sh.appendRow(HEADERS[key]);
    sh.setFrozenRows(1);
    sh.getRange(1, 1, 1, HEADERS[key].length).setFontWeight("bold").setBackground("#f1f3f4");
  } else if (sh.getLastColumn() < HEADERS[key].length) {
    // a newer script version added columns: extend the header row
    sh.getRange(1, 1, 1, HEADERS[key].length).setValues([HEADERS[key]])
      .setFontWeight("bold").setBackground("#f1f3f4");
  }
  return sh;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function norm_(d) {
  return String(d).trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
}

function statusRule_() {
  return SpreadsheetApp.newDataValidation().requireValueInList(STATUS, true).build();
}

// Scraper asks: which domains did the team add that are not checked yet?  Harness asks (action=rows): the Judol tab.
function doGet(e) {
  if (e.parameter.token !== SECRET) return json_({ ok: false, error: "bad token" });
  if (e.parameter.action === "rows") return harnessRows_();
  tab_("judol"); tab_("runs");
  const sh = tab_("manual");
  const n = sh.getLastRow();
  const pending = n > 1
    ? sh.getRange(2, 1, n - 1, 3).getValues().filter(r => r[0] && !r[2]).map(r => norm_(r[0]))
    : [];
  return json_({ ok: true, pending: pending });
}

// Scraper sends: new judol rows, the run summary, results for manually added domains.
// Harness sends (action=update): one approved change to one domain's team columns.
function doPost(e) {
  const body = JSON.parse(e.postData.contents);
  if (body.token !== SECRET) return json_({ ok: false, error: "bad token" });
  if (body.action === "update") return harnessUpdate_(body);
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    let added = 0;
    if (body.judol && body.judol.length) {
      const sh = tab_("judol");
      const last = sh.getLastRow();
      // compare normalized domains, so a row the harness added is not added again by the scraper
      const existing = new Set(last > 1 ? sh.getRange(2, 2, last - 1, 1).getValues().map(r => norm_(r[0])) : []);
      // scraper sends 12 columns + extras; team columns (Status, Checked by, Notes) go in between
      const rows = body.judol.filter(r => !existing.has(norm_(r[1])))
        .map(r => r.slice(0, 12).concat(["To check", "", ""]).concat(r.slice(12)));
      if (rows.length) {
        const start = sh.getLastRow() + 1;
        sh.getRange(start, 1, rows.length, rows[0].length).setValues(rows);
        sh.getRange(start, STATUS_COL, rows.length, 1).setDataValidation(statusRule_());
        added = rows.length;
      }
    }
    if (body.run) tab_("runs").appendRow(body.run);
    if (body.manual_results && body.manual_results.length) {
      const sh = tab_("manual");
      const n = sh.getLastRow();
      if (n > 1) {
        const domains = sh.getRange(2, 1, n - 1, 3).getValues();
        const byDomain = {};
        body.manual_results.forEach(m => byDomain[m.domain] = m);
        domains.forEach((r, i) => {
          const m = byDomain[norm_(r[0])];
          if (m && !r[2]) sh.getRange(i + 2, 3, 1, 3).setValues([[m.result, m.score, m.checked_at]]);
        });
      }
    }
    return json_({ ok: true, added: added });
  } finally {
    lock.releaseLock();
  }
}

function harnessRows_() {
  const v = tab_("judol").getDataRange().getDisplayValues();
  return json_({ ok: true, header: v[0], rows: v.slice(1) });
}

function harnessUpdate_(b) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const sh = tab_("judol");
    const v = sh.getDataRange().getDisplayValues(), h = v[0];
    const dom = norm_(b.domain || "");
    const set = b.set || {};
    if (!dom) return json_({ ok: false, error: "no domain" });
    for (const k of Object.keys(set)) {
      if (HARNESS_EDITABLE.indexOf(k) < 0) return json_({ ok: false, error: "column not editable: " + k });
      if (h.indexOf(k) < 0) {  // a newer harness column (e.g. "Submitted at (WIB)"): add its header at the end once
        sh.getRange(1, h.length + 1).setValue(k);
        h.push(k);
        v.forEach((row, i) => { if (i > 0) row.push(""); });
      }
    }
    const di = h.indexOf("Domain");
    let r = v.findIndex((row, i) => i > 0 && norm_(row[di]) === dom);
    if (r < 0) {
      if (!b.create) return json_({ ok: false, error: "domain not in sheet: " + dom });
      sh.appendRow(h.map(c => c === "Domain" ? dom : c === "URL" ? "https://" + dom + "/" :
                             c === "Found at (WIB)" ? new Date() : c === "Found via" ? "harness" :
                             c === "Status" ? "To check" : ""));
      r = sh.getLastRow() - 1;
      sh.getRange(r + 1, STATUS_COL).setDataValidation(statusRule_());
    } else {
      const conflicts = [];
      for (const [k, old] of Object.entries(b.expect || {})) {
        const i = h.indexOf(k);
        if (i >= 0 && v[r][i] !== old) conflicts.push({ column: k, now: v[r][i], expected: old });
      }
      if (conflicts.length) return json_({ ok: false, error: "conflict", conflicts: conflicts });
    }
    for (const [k, val] of Object.entries(set)) sh.getRange(r + 1, h.indexOf(k) + 1).setValue(val);
    return json_({ ok: true, row: r + 1 });
  } finally {
    lock.releaseLock();
  }
}
