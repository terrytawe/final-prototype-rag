import { detailOf, request } from "./api.js";
import { combobox } from "./combobox.js";
import { multiselect, setValues } from "./multiselect.js";
import { selectbox } from "./selectbox.js";
import { confirmAction, focusFirstInvalid, setFieldError, setStatus, statusLine } from "./messages.js";

const element = (id) => document.getElementById(id);

const viewSwitch = element("view-switch");
const views = {
  ask: [element("chat"), element("disclaimer")],
  ingest: [element("ingest-view")],
  documents: [element("documents-view")],
};
const ingestForm = element("ingest-form");
const ingestTitle = element("ingest-title");
const fileRow = element("file-row");
const fileInput = element("ingest-file");
const retagName = element("retag-name");
const tagFields = element("tag-fields");
const submitButton = element("ingest-submit");
const cancelButton = element("ingest-cancel");
const ingestStatus = element("ingest-status");
const previewBody = element("preview-body");
const documentsBody = element("documents-body");
const documentsStatus = element("documents-status");
const resetPanel = element("reset-panel");
const resetButton = element("reset-button");
const resetStatus = element("reset-status");
const accessForm = element("access-form");
const accessUser = element("access-user");
const accessDocument = element("access-document");
const documentsSearch = element("documents-search");
const documentsFilters = element("documents-filters");
const documentsPager = element("documents-pager");
const documentsRange = element("documents-range");
const documentsPrevious = element("documents-previous");
const documentsNext = element("documents-next");
const accessResult = element("access-result");
const refreshForm = element("refresh-form");
const refreshUser = element("refresh-user");
const refreshStatus = element("refresh-status");

const pollMs = 700;
const pageSize = 25;
const fileTypes = [".pdf", ".docx", ".eml", ".txt", ".md"];
const admin = {
  vocabulary: [],
  rowCount: 0,
  permissions: {},
  retagging: null,
  preview: null,
  previewTimer: null,
  documents: [],
  users: [],
  page: 0,
  notice: null,
  busy: false,
  searchTimer: null,
};

export async function initAdmin() {
  const { status, body } = await request("/api/admin/permissions");
  admin.permissions = status === 200 ? body : {};
  const allowed = Object.values(admin.permissions).some(Boolean);
  viewSwitch.hidden = !allowed;
  if (!allowed) return;
  const vocabulary = await request("/api/admin/vocabulary");
  admin.vocabulary = vocabulary.status === 200 ? vocabulary.body : [];
  buildTagFields();
  buildDocumentFilters();
  updateSubmit();
  resetPanel.hidden = !admin.permissions.reset;
  showView("ask");
}

export function resetAdmin() {
  viewSwitch.hidden = true;
  showView("ask");
  leaveRetag();
  admin.documents = [];
  clearFilters();
}

function showView(name) {
  for (const [view, nodes] of Object.entries(views)) {
    for (const node of nodes) node.hidden = view !== name;
  }
  for (const button of viewSwitch.querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === name));
  }
  if (name === "documents") {
    loadDocuments();
    loadUsers();
  }
}

function label(name) {
  return name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

/**
 * The tag form: one row per area (every field but the last takes one value) with any number of
 * levels (the last field). A row stands for its area with each chosen level, so a reader needs
 * a role covering the area and one of those levels; values are never combined across rows.
 */
function buildTagFields() {
  const row = document.createElement("div");
  row.className = "tag-row";
  const name = document.createElement("span");
  name.id = "combinations-name";
  name.className = "tag-row__name";
  name.textContent = "Who may read it";
  const rows = document.createElement("div");
  rows.id = "combination-rows";
  rows.className = "combination-rows";
  rows.setAttribute("role", "group");
  rows.setAttribute("aria-labelledby", name.id);
  const add = document.createElement("button");
  add.type = "button";
  add.className = "button-quiet combination-add";
  add.textContent = `Add ${singleNames()}`;
  add.addEventListener("click", () => {
    const added = addCombination();
    added.querySelector("select").focus();
  });
  const many = label(manyField().name).toLowerCase();
  const hint = document.createElement("span");
  hint.className = "tag-row__hint";
  hint.textContent = `Each row is one ${singleNames()} and the ${many}s within it that may read the document. ` +
    `A reader needs one role that covers the ${singleNames()} and one of the chosen ${many}s.`;
  row.append(name, rows, add, hint);
  tagFields.replaceChildren(row);
  setTags([]);
}

function combinationRows() {
  return [...tagFields.querySelectorAll(".combination")];
}

/** The field that takes several values in a row: the last one in the vocabulary. */
function manyField() {
  return admin.vocabulary[admin.vocabulary.length - 1];
}

/** The fields that take one value in a row, as text: "area" for this realm. */
function singleNames() {
  return admin.vocabulary.slice(0, -1).map((attribute) => label(attribute.name).toLowerCase()).join(" and ");
}

/**
 * Add a row; `values` holds one value per single field and a list for the last field.
 *
 * Args:
 *   values: Such as `{ area: "finance", level: ["1", "2"] }`; missing fields start empty.
 *
 * Returns:
 *   The new row.
 */
function addCombination(values = {}) {
  admin.rowCount += 1;
  const row = document.createElement("div");
  row.className = "combination";
  for (const attribute of admin.vocabulary) {
    const many = attribute === manyField();
    const cell = document.createElement("div");
    cell.className = "combination__field";
    const select = document.createElement("select");
    select.className = "field";
    select.id = `combination-${admin.rowCount}-${attribute.name}`;
    select.dataset.attribute = attribute.name;
    select.multiple = many;
    select.setAttribute("aria-label", label(attribute.name));
    if (!many) select.add(new Option(`Choose ${label(attribute.name).toLowerCase()}`, ""));
    for (const value of attribute.values) select.add(new Option(value, value));
    cell.append(select);
    if (many) {
      multiselect(select, `Choose ${label(attribute.name).toLowerCase()}s`);
      setValues(select, values[attribute.name] ?? []);
    } else {
      select.value = values[attribute.name] ?? "";
      selectbox(select);
    }
    row.append(cell);
  }
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "icon-button combination__remove";
  remove.setAttribute("aria-label", "Remove this row");
  remove.addEventListener("click", () => {
    row.remove();
    numberRows();
    schedulePreview();
  });
  row.append(remove);
  tagFields.querySelector("#combination-rows").append(row);
  numberRows();
  return row;
}

/** Name each row for screen readers, and keep at least one row on the form. */
function numberRows() {
  const rows = combinationRows();
  for (const [n, row] of rows.entries()) {
    row.setAttribute("aria-label", `Row ${n + 1}`);
    row.querySelector(".combination__remove").hidden = rows.length === 1;
  }
}

/** A row's values: one per single field, and a list for the last field. */
function rowValues(row) {
  return Object.fromEntries(
    [...row.querySelectorAll("select")].map((select) => [
      select.dataset.attribute,
      select.multiple ? [...select.selectedOptions].map((option) => option.value) : select.value,
    ]),
  );
}

/** The complete rows, each spread into one combination per chosen value of the last field. */
function currentTags() {
  const many = manyField().name;
  return combinationRows().flatMap((row) => {
    const values = rowValues(row);
    const singles = Object.fromEntries(Object.entries(values).filter(([name]) => name !== many));
    if (!Object.values(singles).every(Boolean)) return [];
    return values[many].map((value) => ({ ...singles, [many]: value }));
  });
}

/** Show stored combinations as rows: those sharing every single field become one row. */
function setTags(tags) {
  const many = manyField().name;
  const rows = new Map();
  for (const combination of tags) {
    const singles = Object.fromEntries(admin.vocabulary.slice(0, -1).map((a) => [a.name, combination[a.name]]));
    const key = JSON.stringify(singles);
    if (!rows.has(key)) rows.set(key, { ...singles, [many]: [] });
    rows.get(key)[many].push(combination[many]);
  }
  tagFields.querySelector("#combination-rows").replaceChildren();
  for (const values of rows.size ? rows.values() : [{}]) addCombination(values);
}

/** A combination in short form, such as "hr · 3", fields in vocabulary order. */
function combinationText(combination) {
  return admin.vocabulary.map((attribute) => combination[attribute.name]).join(" · ");
}

function combinationTitle(combination) {
  return admin.vocabulary.map((a) => `${label(a.name)}: ${combination[a.name]}`).join(", ");
}

function combinationChip(combination) {
  const chip = document.createElement("span");
  chip.className = "chip";
  chip.textContent = combinationText(combination);
  chip.title = combinationTitle(combination);
  return chip;
}

function schedulePreview() {
  clearTimeout(admin.previewTimer);
  admin.previewTimer = setTimeout(refreshPreview, 200);
}

async function refreshPreview() {
  clearTimeout(admin.previewTimer);
  const tags = currentTags();
  if (tags.length === 0) {
    admin.preview = null;
    previewBody.innerHTML = '<p class="muted">Choose the document\'s values to see which roles grant them.</p>';
    return;
  }
  const { status, body } = await request("/api/admin/preview", { method: "POST", body: { tags } });
  admin.preview = status === 200 ? body : null;
  renderPreview(status, body);
}

function renderPreview(status, body) {
  previewBody.replaceChildren();
  if (status !== 200) {
    previewBody.append(statusLine(detailOf(body) ?? "The preview is not available.", "error"));
    return;
  }
  if (body.problems.length) {
    previewBody.append(paragraph("These values cannot be used yet:", "muted"));
    const list = document.createElement("ul");
    list.className = "problems";
    for (const problem of body.problems) list.append(item(problem));
    previewBody.append(list);
    return;
  }
  const people = body.readers.length;
  previewBody.append(
    paragraph(
      body.roles.length
        ? `${body.roles.length} ${body.roles.length === 1 ? "role grants" : "roles grant"} these values. ${people} ${people === 1 ? "person" : "people"} will be able to read the document.`
        : "No role grants these values. Nobody will be able to read this document until a role is given access to these values.",
      body.roles.length ? "preview__summary" : "preview__summary preview__summary--none",
    ),
  );
  const list = document.createElement("ul");
  list.className = "roles";
  for (const role of body.roles) {
    const entry = document.createElement("li");
    entry.className = "role";
    const name = document.createElement("p");
    name.className = "role__name mono";
    name.textContent = role.name;
    const description = paragraph(role.description, "role__description");
    const holders = document.createElement("p");
    holders.className = "role__holders";
    for (const holder of role.holders) {
      const chip = document.createElement("span");
      chip.className = "chip mono";
      chip.textContent = holder;
      holders.append(chip);
    }
    if (!role.holders.length) holders.append(paragraph("Nobody holds this role today.", "muted"));
    const covers = paragraph("Covers ", "role__covers");
    for (const combination of role.covers) covers.append(combinationChip(combination));
    entry.append(name, description, covers, holders);
    list.append(entry);
  }
  previewBody.append(list);
}

/** Only a missing permission or a running job disables the button; anything else is explained on submit. */
function updateSubmit() {
  const action = admin.retagging ? "change" : "create";
  submitButton.disabled = admin.busy || !admin.permissions[action];
  submitButton.title = admin.permissions[action] ? "" : `Your roles do not allow you to ${action} documents.`;
}

/** Outcome lines under the ingest form, failures drawn as errors. */
function showOutcomes(outcomes) {
  ingestStatus.replaceChildren(
    ...outcomes.map((outcome) => statusLine(outcome.text, outcome.failed ? "error" : "success")),
  );
}

function fileProblem(files) {
  if (!files.length) return "Choose at least one document.";
  const unsupported = files.filter(
    (file) => !fileTypes.some((type) => file.name.toLowerCase().endsWith(type)),
  );
  if (!unsupported.length) return "";
  const names = unsupported.map((file) => file.name).join(", ");
  return `${names} ${unsupported.length === 1 ? "is not a" : "are not"} PDF, Word, email, text or Markdown ${unsupported.length === 1 ? "file" : "files"}.`;
}

/** Check the form and mark every problem; true when it may be sent. */
async function validateIngest(files) {
  const fields = [];
  if (!admin.retagging) {
    setFieldError(fileInput, fileProblem(files));
    fields.push(fileInput);
  }
  const seen = new Set();
  for (const row of combinationRows()) {
    const selects = [...row.querySelectorAll("select")];
    for (const select of selects) {
      const name = label(select.dataset.attribute).toLowerCase();
      const problem = select.multiple
        ? (select.selectedOptions.length ? "" : `Choose at least one ${name}.`)
        : (select.value ? "" : `Choose the ${name}.`);
      setFieldError(select, problem);
      fields.push(select);
    }
    // Two rows for one area would list its combinations twice, so each area gets one row.
    const singles = selects.filter((select) => !select.multiple);
    const values = singles.map((select) => select.value);
    if (!values.every(Boolean)) continue;
    const key = JSON.stringify(values);
    if (seen.has(key)) {
      const many = label(manyField().name).toLowerCase();
      setFieldError(singles[0], `${values.join(" · ")} already has a row; add the ${many}s there.`);
    }
    seen.add(key);
  }
  if (focusFirstInvalid(fields)) {
    showOutcomes([]);
    return false;
  }
  await refreshPreview();
  if (!admin.preview) {
    showOutcomes([{ text: "The values could not be checked, so nothing was sent. Try again.", failed: true }]);
    return false;
  }
  if (admin.preview.problems.length) {
    showOutcomes([
      { text: "These values cannot be used yet; the reasons are listed under “Who will be able to read it”.", failed: true },
    ]);
    return false;
  }
  return true;
}

async function submitIngest(event) {
  event.preventDefault();
  const files = [...fileInput.files];
  if (!(await validateIngest(files))) return;
  admin.busy = true;
  updateSubmit();
  const tags = currentTags();
  if (admin.retagging) {
    setStatus(ingestStatus, "Saving the new values…", "progress");
    const response = await request(`/api/admin/documents/${encodePath(admin.retagging)}/tags`, {
      method: "PUT",
      body: { tags },
    });
    showOutcomes([
      response.status === 202
        ? await waitForJob()
        : { text: detailOf(response.body) ?? "The document could not be retagged.", failed: true },
    ]);
    leaveRetag();
    admin.busy = false;
    updateSubmit();
    return;
  }
  // One at a time: the backend runs a single indexing job, and each file reports its own outcome.
  const outcomes = [];
  for (const [index, file] of files.entries()) {
    setStatus(ingestStatus, `Ingesting ${index + 1} of ${files.length}: ${file.name}…`, "progress");
    const form = new FormData();
    form.append("file", file);
    form.append("tags", JSON.stringify(tags));
    const response = await request("/api/admin/documents", { method: "POST", form });
    outcomes.push(
      response.status === 202
        ? await waitForJob()
        : { text: `Failed: ${file.name} ${detailOf(response.body) ?? "could not be ingested."}`, failed: true },
    );
  }
  showOutcomes(outcomes);
  fileInput.value = "";
  admin.busy = false;
  updateSubmit();
}

/** Wait for the indexing job to finish; its outcome as `{ text, failed }`. */
async function waitForJob() {
  for (;;) {
    const { status, body } = await request("/api/admin/indexing-status");
    if (status !== 200) return { text: detailOf(body) ?? "The job status is not available.", failed: true };
    if (body.state !== "running") {
      const failed = body.state === "failed";
      return { text: `${failed ? "Failed" : "Done"}: ${body.document} ${body.outcome}`, failed };
    }
    await new Promise((resolve) => setTimeout(resolve, pollMs));
  }
}

function clearIngestErrors() {
  setFieldError(fileInput, "");
  for (const select of tagFields.querySelectorAll("select")) setFieldError(select, "");
}

function startRetag(entry) {
  admin.retagging = entry.name;
  ingestTitle.textContent = "Retag a document";
  fileRow.hidden = true;
  retagName.hidden = false;
  retagName.textContent = entry.name;
  cancelButton.hidden = false;
  submitButton.textContent = "Save values";
  showOutcomes([]);
  clearIngestErrors();
  setTags(entry.tags);
  showView("ingest");
  refreshPreview();
}

function leaveRetag() {
  admin.retagging = null;
  ingestTitle.textContent = "Ingest a document";
  fileRow.hidden = false;
  retagName.hidden = true;
  cancelButton.hidden = true;
  submitButton.textContent = "Ingest";
  clearIngestErrors();
  updateSubmit();
}

/** Fetch the admin's documents and redraw; `notice`, a job outcome, is shown above the table. */
async function loadDocuments(notice = null) {
  if (!admin.documents.length) setStatus(documentsStatus, "Loading…", "progress");
  const { status, body } = await request("/api/admin/documents");
  if (status !== 200) {
    admin.documents = [];
    documentsBody.replaceChildren();
    documentsPager.hidden = true;
    setStatus(documentsStatus, detailOf(body) ?? "The documents could not be listed.", "error");
    return;
  }
  admin.documents = body;
  admin.notice = notice;
  renderDocuments();
}

/** Usernames for suggestions; without them the forms still accept any typed name. */
async function loadUsers() {
  const { status, body } = await request("/api/admin/users");
  admin.users = status === 200 ? body : [];
}

function buildDocumentFilters() {
  documentsFilters.replaceChildren();
  for (const attribute of admin.vocabulary) {
    const select = document.createElement("select");
    select.className = "field";
    select.dataset.attribute = attribute.name;
    select.setAttribute("aria-label", `Filter by ${label(attribute.name).toLowerCase()}`);
    select.add(new Option(`Any ${label(attribute.name).toLowerCase()}`, ""));
    for (const value of attribute.values) {
      select.add(new Option(`${label(attribute.name)}: ${value}`, value));
    }
    documentsFilters.append(select);
    selectbox(select);
  }
}

function chosenFilters() {
  const chosen = {};
  for (const select of documentsFilters.querySelectorAll("select")) {
    if (select.value) chosen[select.dataset.attribute] = select.value;
  }
  return chosen;
}

/**
 * Every search word must appear in the name or the values, and one combination must carry every
 * chosen filter value: filters, like readers, never combine values across combinations.
 */
function matches(entry, words, chosen) {
  const values = entry.tags.map(combinationTitle);
  const text = [entry.name, ...values].join(" ").toLowerCase();
  const filters = Object.entries(chosen);
  return (
    words.every((word) => text.includes(word)) &&
    (!filters.length ||
      entry.tags.some((combination) => filters.every(([name, value]) => combination[name] === value)))
  );
}

function renderDocuments() {
  const words = documentsSearch.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const chosen = chosenFilters();
  const filtering = words.length > 0 || Object.keys(chosen).length > 0;
  const found = admin.documents.filter((entry) => matches(entry, words, chosen));
  const pages = Math.max(1, Math.ceil(found.length / pageSize));
  admin.page = Math.min(admin.page, pages - 1);
  const start = admin.page * pageSize;
  const shown = found.slice(start, start + pageSize);

  documentsBody.replaceChildren(...shown.map(documentRow));
  documentsBody.closest(".table-wrap").hidden = shown.length === 0;
  setStatus(documentsStatus, "");
  if (!admin.documents.length) {
    setStatus(documentsStatus, "No documents have been ingested yet.");
  } else if (!found.length) {
    documentsStatus.replaceChildren(
      "No documents match these filters. ",
      button("Clear filters", clearFilters, false),
    );
  } else {
    setStatus(documentsStatus, admin.notice?.text ?? "", admin.notice?.failed ? "error" : "success");
  }

  documentsPager.hidden = found.length === 0;
  const all = admin.documents.length;
  const range = `${start + 1}–${start + shown.length}`;
  if (!filtering) {
    documentsRange.textContent =
      pages > 1 ? `Showing ${range} of ${all} documents` : `${all} ${all === 1 ? "document" : "documents"}`;
  } else {
    documentsRange.textContent =
      pages > 1
        ? `Showing ${range} of ${found.length} matching documents, ${all} in all`
        : `${found.length} of ${all} documents ${found.length === 1 ? "matches" : "match"}`;
  }
  documentsPrevious.parentElement.hidden = pages === 1;
  documentsPrevious.disabled = admin.page === 0;
  documentsNext.disabled = admin.page >= pages - 1;
}

function filtersChanged() {
  admin.page = 0;
  admin.notice = null;
  renderDocuments();
}

function clearFilters() {
  documentsSearch.value = "";
  for (const select of documentsFilters.querySelectorAll("select")) select.value = "";
  filtersChanged();
}

function turnPage(step) {
  admin.page += step;
  renderDocuments();
  documentsBody.closest(".panel").scrollIntoView({ block: "start", behavior: "smooth" });
}

function documentRow(entry) {
  const row = document.createElement("tr");
  const name = document.createElement("td");
  name.className = "mono";
  name.textContent = entry.name;
  const values = document.createElement("td");
  for (const combination of entry.tags) values.append(combinationChip(combination));
  if (entry.problem) {
    const outdated = document.createElement("span");
    outdated.className = "chip chip--error";
    outdated.textContent = "Outdated tags";
    outdated.title = `${entry.problem}. Nobody can read it; retag or delete it.`;
    values.append(outdated);
  }
  const size = document.createElement("td");
  size.className = "numeric";
  size.textContent = `${Math.max(1, Math.round(entry.size_bytes / 1024))} KB`;
  const actions = document.createElement("td");
  actions.className = "row-actions";
  const retag = button("Retag", () => startRetag(entry), !entry.may.includes("change"));
  const remove = button("Delete", () => confirmDelete(entry), !entry.may.includes("delete"));
  actions.append(retag, remove);
  row.append(name, values, size, actions);
  return row;
}

async function confirmDelete(entry) {
  const confirmed = await confirmAction({
    title: "Delete this document?",
    body: `${entry.name} and all of its passages will be removed, so nobody can find it in answers any more. This cannot be undone.`,
    confirm: "Delete document",
  });
  if (confirmed) deleteDocument(entry);
}

async function deleteDocument(entry) {
  setStatus(documentsStatus, `Deleting ${entry.name}…`, "progress");
  const { status, body } = await request(`/api/admin/documents/${encodePath(entry.name)}`, { method: "DELETE" });
  if (status !== 202) {
    setStatus(documentsStatus, detailOf(body) ?? "The document could not be deleted.", "error");
    return;
  }
  loadDocuments(await waitForJob());
}

async function checkAccess(event) {
  event.preventDefault();
  const user = accessUser.value.trim();
  const name = accessDocument.value.trim();
  setFieldError(accessUser, user ? "" : "Enter the person's user name.");
  if (!name) {
    setFieldError(accessDocument, "Choose a document.");
  } else if (!admin.documents.some((entry) => entry.name === name)) {
    setFieldError(accessDocument, "No document has this name; choose one from the suggestions.");
  } else {
    setFieldError(accessDocument, "");
  }
  if (focusFirstInvalid([accessUser, accessDocument])) {
    accessResult.replaceChildren();
    return;
  }
  accessResult.replaceChildren(statusLine("Checking…", "progress"));
  const query = new URLSearchParams({ user, document: name });
  const { status, body } = await request(`/api/admin/explain?${query}`);
  if (status === 404 && detailOf(body)?.startsWith("no user")) {
    accessResult.replaceChildren();
    setFieldError(accessUser, `There is no user named ${user}.`);
    accessUser.focus();
    return;
  }
  if (status !== 200) {
    accessResult.replaceChildren(statusLine(detailOf(body) ?? "Access could not be checked.", "error"));
    return;
  }
  const verdict = body.allowed
    ? `${user} can read ${body.document}.`
    : `${user} cannot read ${body.document}${body.reason ? `: ${body.reason}` : "."}`;
  const nodes = [paragraph(verdict, body.allowed ? "preview__summary" : "preview__summary preview__summary--none")];
  if (body.via.length) {
    const list = document.createElement("ul");
    list.className = "reasons";
    for (const permission of body.via) {
      const entry = item("");
      const chip = document.createElement("span");
      chip.className = "chip mono";
      chip.textContent = permission;
      entry.append(chip, " covers ");
      for (const combination of body.covers[permission] ?? []) entry.append(combinationChip(combination));
      list.append(entry);
    }
    nodes.push(paragraph("Allowed by:", "muted"), list);
  }
  if (body.refused.length) {
    const list = document.createElement("ul");
    list.className = "reasons";
    for (const [permission, reason] of body.refused) list.append(item(`${permission}: ${reason}`));
    nodes.push(paragraph("Permissions that do not reach it:", "muted"), list);
  }
  accessResult.replaceChildren(...nodes);
}

async function refreshPermissions(event) {
  event.preventDefault();
  const user = refreshUser.value.trim();
  setFieldError(refreshUser, "");
  setStatus(refreshStatus, "Refreshing…", "progress");
  const { status, body } = await request("/api/admin/refresh-permissions", {
    method: "POST",
    body: user ? { user } : undefined,
  });
  if (status === 404 && detailOf(body)?.startsWith("no user")) {
    setStatus(refreshStatus, "");
    setFieldError(refreshUser, `There is no user named ${user}.`);
    refreshUser.focus();
    return;
  }
  if (status !== 200) {
    setStatus(refreshStatus, detailOf(body) ?? "Permissions could not be refreshed.", "error");
    return;
  }
  const who = body.user === "*" ? "everyone" : body.user;
  setStatus(refreshStatus, `Refreshed for ${who}: their next request reads Keycloak again.`, "success");
}

async function resetSystem() {
  const count = admin.documents.length;
  const confirmed = await confirmAction({
    title: "Reset the system?",
    body: `${count ? `All ${count} ingested ${count === 1 ? "document" : "documents"}` : "Every ingested document"}, their passages and the list of their values will be removed. Roles and users in Keycloak are not changed. This cannot be undone.`,
    confirm: "Reset system",
  });
  if (!confirmed) return;
  resetButton.disabled = true;
  setStatus(resetStatus, "Removing every document…", "progress");
  const { status, body } = await request("/api/admin/reset", { method: "POST" });
  const outcome =
    status === 202 ? await waitForJob() : { text: detailOf(body) ?? "The system could not be reset.", failed: true };
  setStatus(resetStatus, outcome.text, outcome.failed ? "error" : "success");
  resetButton.disabled = false;
  loadDocuments();
}

function encodePath(name) {
  return name.split("/").map(encodeURIComponent).join("/");
}

function paragraph(text, className) {
  const node = document.createElement("p");
  node.className = className;
  node.textContent = text;
  return node;
}

function item(text) {
  const node = document.createElement("li");
  node.textContent = text;
  return node;
}

function button(text, onClick, disabled) {
  const node = document.createElement("button");
  node.type = "button";
  node.className = "button-quiet";
  node.textContent = text;
  node.disabled = disabled;
  node.title = disabled ? "Your roles do not allow this for this document." : "";
  node.addEventListener("click", onClick);
  return node;
}

viewSwitch.addEventListener("click", (event) => {
  const target = event.target.closest("button[data-view]");
  if (target) showView(target.dataset.view);
});
tagFields.addEventListener("change", (event) => {
  // A duplicate's message sits on another select of the row, so the whole row is cleared.
  const row = event.target.closest(".combination");
  for (const select of row?.querySelectorAll("select") ?? []) setFieldError(select, "");
  schedulePreview();
});
fileInput.addEventListener("change", () => setFieldError(fileInput, ""));
ingestForm.addEventListener("submit", submitIngest);
resetButton.addEventListener("click", resetSystem);
accessForm.addEventListener("submit", checkAccess);
refreshForm.addEventListener("submit", refreshPermissions);
combobox(accessUser, () => admin.users);
for (const input of [accessUser, accessDocument, refreshUser]) {
  input.addEventListener("input", () => setFieldError(input, ""));
}
combobox(accessDocument, () => admin.documents.map((entry) => entry.name));
combobox(refreshUser, () => admin.users);
documentsSearch.addEventListener("input", () => {
  clearTimeout(admin.searchTimer);
  admin.searchTimer = setTimeout(filtersChanged, 150);
});
documentsFilters.addEventListener("change", filtersChanged);
documentsPrevious.addEventListener("click", () => turnPage(-1));
documentsNext.addEventListener("click", () => turnPage(1));
cancelButton.addEventListener("click", () => {
  leaveRetag();
  showView("documents");
});
