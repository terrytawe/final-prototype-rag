// Numbers lists of selects that have no id, so every list id is unique.
let made = 0;
// Redraws each wrapped select's tokens, for values set in code.
const renderers = new WeakMap();

/**
 * A token box in place of a native multiple select: chosen values show as chips in the field,
 * and typing narrows the list of values to pick from.
 *
 * The select stays in the page, hidden, as the source of truth: its selected options, data
 * attributes and change events work as before. Follows the WAI-ARIA editable combobox pattern
 * with a multi-select listbox: typing opens and filters the list, the arrows move, Enter picks
 * or drops a value and keeps the list open, Escape closes, Backspace in an empty input drops
 * the last value.
 *
 * Args:
 *   select: A select with `multiple` set and its options already added.
 *   placeholder: The input's hint while nothing is chosen.
 *
 * Returns:
 *   The wrapper to put in the page where the select belongs.
 */
export function multiselect(select, placeholder) {
  made += 1;
  const wrapper = document.createElement("div");
  wrapper.className = "multi-select";
  const box = document.createElement("div");
  box.className = "field multi-select__box";
  const tokens = document.createElement("span");
  tokens.className = "multi-select__tokens";
  const input = document.createElement("input");
  input.type = "text";
  input.className = "multi-select__input";
  if (select.id) input.id = `${select.id}-input`;
  input.autocomplete = "off";
  input.spellcheck = false;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-label", select.getAttribute("aria-label") ?? "");
  box.append(tokens, input);
  const list = document.createElement("ul");
  list.id = `${select.id || `multi-select-${made}`}-list`;
  list.className = "combo__list multi-select__list";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-multiselectable", "true");
  list.hidden = true;
  input.setAttribute("aria-controls", list.id);

  // The select keeps its place after the box, so a field message added after it lands under
  // the box; it is hidden from people and from the tab order.
  select.classList.add("select-box__native");
  select.tabIndex = -1;
  select.setAttribute("aria-hidden", "true");
  select.replaceWith(wrapper);
  wrapper.append(box, list, select);

  let active = -1;

  function shown() {
    const query = input.value.trim().toLowerCase();
    return [...select.options].filter((option) => option.textContent.toLowerCase().startsWith(query));
  }

  function renderTokens() {
    tokens.replaceChildren(
      ...[...select.selectedOptions].map((option) => {
        const token = document.createElement("span");
        token.className = "chip multi-select__token";
        token.textContent = option.textContent;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "multi-select__remove";
        remove.tabIndex = -1;
        remove.setAttribute("aria-label", `Remove ${option.textContent}`);
        // mousedown, not click: the input keeps focus, so the list does not close and reopen.
        remove.addEventListener("mousedown", (event) => {
          event.preventDefault();
          event.stopPropagation();
          toggle(option);
        });
        token.append(remove);
        return token;
      }),
    );
    input.placeholder = select.selectedOptions.length ? "" : placeholder;
  }

  function renderList() {
    const options = shown();
    if (!options.length) {
      const empty = document.createElement("li");
      empty.className = "combo__empty";
      empty.textContent = "No matching value";
      list.replaceChildren(empty);
      input.removeAttribute("aria-activedescendant");
      return;
    }
    active = Math.max(0, Math.min(options.length - 1, active));
    list.replaceChildren(
      ...options.map((option, n) => {
        const item = document.createElement("li");
        item.id = `${list.id}-${option.index}`;
        item.className = "combo__option select-box__option";
        item.classList.toggle("is-active", n === active);
        item.setAttribute("role", "option");
        item.setAttribute("aria-selected", String(option.selected));
        item.textContent = option.textContent;
        item.addEventListener("mousedown", (event) => {
          event.preventDefault();
          active = n;
          toggle(option);
        });
        return item;
      }),
    );
    input.setAttribute("aria-activedescendant", list.children[active].id);
    list.children[active].scrollIntoView({ block: "nearest" });
  }

  function open() {
    if (!list.hidden) return;
    active = 0;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    renderList();
  }

  function close() {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    input.value = "";
    active = -1;
  }

  function toggle(option) {
    option.selected = !option.selected;
    input.value = "";
    renderTokens();
    if (!list.hidden) renderList();
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // A press on the box toggles the list, as on a select; focusing the input opens it.
  box.addEventListener("mousedown", (event) => {
    if (event.target === input) return;
    event.preventDefault();
    if (document.activeElement !== input) input.focus();
    else if (list.hidden) open();
    else close();
  });
  input.addEventListener("mousedown", () => {
    if (document.activeElement === input && list.hidden) open();
  });
  input.addEventListener("focus", open);
  input.addEventListener("blur", close);
  input.addEventListener("input", () => {
    active = 0;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    renderList();
  });
  input.addEventListener("keydown", (event) => {
    const count = shown().length;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) open();
      else {
        active += event.key === "ArrowDown" ? 1 : -1;
        renderList();
      }
    } else if ((event.key === "Home" || event.key === "End") && !list.hidden) {
      event.preventDefault();
      active = event.key === "Home" ? 0 : count - 1;
      renderList();
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (list.hidden) open();
      else if (count) toggle(shown()[active]);
    } else if (event.key === "Escape" && !list.hidden) {
      event.preventDefault();
      close();
    } else if (event.key === "Backspace" && !input.value && select.selectedOptions.length) {
      const chosen = select.selectedOptions;
      toggle(chosen[chosen.length - 1]);
    }
  });

  // Field messages and focus go to the select, which people never see; pass both on.
  select.addEventListener("focus", () => input.focus());
  new MutationObserver(() => {
    for (const name of ["aria-invalid", "aria-describedby"]) {
      const value = select.getAttribute(name);
      if (value === null) input.removeAttribute(name);
      else input.setAttribute(name, value);
    }
    // The box draws the field, so it carries the red border.
    box.toggleAttribute("aria-invalid", select.hasAttribute("aria-invalid"));
    if (box.hasAttribute("aria-invalid")) box.setAttribute("aria-invalid", "true");
  }).observe(select, { attributes: true, attributeFilter: ["aria-invalid", "aria-describedby"] });

  renderers.set(select, renderTokens);
  renderTokens();
  return wrapper;
}

/** Choose exactly `values` in a select wrapped by `multiselect`, without a change event. */
export function setValues(select, values) {
  for (const option of select.options) option.selected = values.includes(option.value);
  renderers.get(select)?.();
}
