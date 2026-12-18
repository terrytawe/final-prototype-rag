/** Show `message` under a field and mark it invalid; an empty message clears both. */
export function setFieldError(input, message) {
  const id = `${input.id}-error`;
  let note = document.getElementById(id);
  if (!message) {
    note?.remove();
    input.removeAttribute("aria-invalid");
    input.removeAttribute("aria-describedby");
    return;
  }
  if (!note) {
    note = document.createElement("p");
    note.id = id;
    note.className = "field-error";
    input.after(note);
  }
  note.textContent = message;
  input.setAttribute("aria-invalid", "true");
  input.setAttribute("aria-describedby", id);
}

/** Focus the first of `inputs` marked invalid; true when there was one. */
export function focusFirstInvalid(inputs) {
  const invalid = inputs.find((input) => input.hasAttribute("aria-invalid"));
  invalid?.focus();
  return Boolean(invalid);
}

const kinds = ["error", "success", "progress"];

/**
 * Set a status line's text and its kind: "error", "success", "progress", or none for plain text.
 * Each kind has its own color and icon, the same on every screen.
 */
export function setStatus(node, text, kind = "") {
  node.textContent = text;
  for (const name of kinds) node.classList.toggle(`is-${name}`, Boolean(text) && kind === name);
}

/** A paragraph drawn as a status line of `kind`. */
export function statusLine(text, kind = "") {
  const node = document.createElement("p");
  setStatus(node, text, kind);
  return node;
}

const dialog = document.getElementById("confirm-dialog");

/**
 * Ask before an action that cannot be undone, in the app's own dialog rather than window.confirm,
 * which cannot be styled. Cancel has the focus, so Enter alone never confirms.
 *
 * Args:
 *   options.title: The question, e.g. "Delete this document?".
 *   options.body: What will happen.
 *   options.confirm: The confirm button's label, naming the action.
 *
 * Returns:
 *   A promise of true when confirmed, false when cancelled or dismissed with Escape.
 */
export function confirmAction({ title, body, confirm }) {
  dialog.querySelector(".dialog__title").textContent = title;
  dialog.querySelector(".dialog__body").textContent = body;
  dialog.querySelector('[value="confirm"]').textContent = confirm;
  dialog.returnValue = "";
  dialog.showModal();
  dialog.querySelector('[value="cancel"]').focus();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true });
  });
}

dialog.addEventListener("click", (event) => {
  if (event.target === dialog) dialog.close("cancel");
});
