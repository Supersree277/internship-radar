// Paste this into Extensions > Apps Script in your tracker sheet.
// Change TOKEN to a long random password, and use the same one as the SHEET_TOKEN secret on GitHub.
const TOKEN = 'CHANGE-ME';
const TAB = 'Roles';
const HEADERS = ['Status', 'Outreach', 'Applied on', 'Notes', 'Tier', 'Score', 'Type', 'Company', 'Role', 'Location', 'Posted',
  'Deadline', 'Apply', 'Resume', 'Heads up', 'Find recruiter', 'Find Purdue alum', 'LinkedIn note (under 200)', 'Longer message', 'Source', 'Found', 'ID'];
const FIELDS = [null, null, null, null, 'tier', 'score', 'category', 'company', 'title', 'location', 'posted',
  'deadline', 'apply_link', 'resume', 'flags', 'find_recruiter', 'find_purdue_alum', 'connection_note', 'message', 'source', 'found', 'id'];
const STATUS = ['New', 'Applied', 'Interview', 'Offer', 'Rejected', 'Skipped'];
const OUTREACH = ['Sent', 'Replied', 'Skipped'];

function setup() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sh = ss.getSheetByName(TAB) || ss.insertSheet(TAB, 0);
  sh.getRange(1, 1, 1, HEADERS.length).setValues([HEADERS]).setFontWeight('bold');
  sh.setFrozenRows(1);
  const list = (v) => SpreadsheetApp.newDataValidation().requireValueInList(v, true).build();
  sh.getRange('A2:A').setDataValidation(list(STATUS));
  sh.getRange('B2:B').setDataValidation(list(OUTREACH));
  const rule = (t, c) => SpreadsheetApp.newConditionalFormatRule().whenTextEqualTo(t).setBackground(c).setRanges([sh.getRange('A2:E')]).build();
  sh.setConditionalFormatRules([rule('Strong', '#d9ead3'), rule('Applied', '#cfe2f3'), rule('Interview', '#ffe599'), rule('Rejected', '#eeeeee')]);
  if (!sh.getFilter()) sh.getRange(1, 1, sh.getMaxRows(), HEADERS.length).createFilter();
  return sh;
}

// Job posts are written by strangers. A leading ' stops one from running as a formula in your sheet.
function safe(v) {
  v = v == null ? '' : v;
  return typeof v === 'string' && /^[=+\-@]/.test(v) ? "'" + v : v;
}

function doPost(e) {
  const reply = (o) => ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
  let body;
  try { body = JSON.parse(e.postData.contents); } catch (err) { return reply({ ok: false, error: 'bad request' }); }
  if (TOKEN === 'CHANGE-ME' || body.token !== TOKEN) return reply({ ok: false, error: 'wrong token' });
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(TAB) || setup();
    const last = sh.getLastRow();
    const have = new Set(last > 1 ? sh.getRange(2, HEADERS.length, last - 1, 1).getValues().map((r) => String(r[0])) : []);
    const rows = (body.rows || []).filter((r) => !have.has(String(r.id)))
      .map((r) => FIELDS.map((f, i) => (i === 0 ? 'New' : f ? safe(r[f]) : '')));
    // Added at the bottom, so your own Status and Notes cells never move.
    if (rows.length) {
      const start = last + 1;
      const missing = start + rows.length - 1 - sh.getMaxRows();
      if (missing > 0) sh.insertRowsAfter(sh.getMaxRows(), missing + 200);
      sh.getRange(start, 1, rows.length, HEADERS.length).setValues(rows);
    }
    return reply({ ok: true, added: rows.length });
  } finally {
    lock.releaseLock();
  }
}

// Fills in the date when you mark something Applied, and reminds you about outreach on strong matches.
function onEdit(e) {
  const sh = e.range.getSheet();
  if (sh.getName() !== TAB || e.range.getColumn() !== 1 || e.range.getRow() < 2 || e.value !== 'Applied') return;
  const row = e.range.getRow();
  if (!sh.getRange(row, 3).getValue()) sh.getRange(row, 3).setValue(new Date());
  if (sh.getRange(row, 5).getValue() === 'Strong' && !sh.getRange(row, 2).getValue()) {
    SpreadsheetApp.getActive().toast('Strong match with no outreach yet. Message the recruiter, or set Outreach to Skipped.', 'Before you move on', 10);
  }
}
