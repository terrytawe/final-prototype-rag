/**
 * Turn a text input inside a `.combo` wrapper into a combobox with suggestions as you type.
 *
 * Follows the WAI-ARIA combobox pattern: arrow keys move through the list, Enter picks,
 * Escape closes. Typing anything else stays allowed; the list only helps.
 *
 * @param {HTMLInputElement} input The text input.
 * @param {() => string[]} options Gives the current suggestions; called on every keystroke.
 */
export function combobox(input, options) {
  const maxShown = 8;
  const list = document.createElement("ul");
  list.id = `${input.id}-list`;
  list.className = "combo__list";
  list.setAttribute("role", "listbox");
  list.hidden = true;
  input.after(list);
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-expanded", "false");
  input.autocomplete = "off";

  let shown = [];
  let active = -1;

  function close() {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    active = -1;
  }

  function highlight(index) {
    active = index;
    for (const [n, item] of [...list.children].entries()) {
      item.setAttribute("aria-selected", String(n === index));
      if (n === index) {
        input.setAttribute("aria-activedescendant", item.id);
        item.scrollIntoView({ block: "nearest" });
      }
    }
  }

  function pick(value) {
    input.value = value;
    close();
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function option(value, query, n) {
    const item = document.createElement("li");
    item.id = `${list.id}-${n}`;
    item.className = "combo__option";
    item.setAttribute("role", "option");
    item.setAttribute("aria-selected", "false");
    const at = value.toLowerCase().indexOf(query);
    if (query && at >= 0) {
      const match = document.createElement("mark");
      match.textContent = value.slice(at, at + query.length);
      item.append(value.slice(0, at), match, value.slice(at + query.length));
    } else {
      item.textContent = value;
    }
    // mousedown, not click: it fires before the input loses focus and closes the list.
    item.addEventListener("mousedown", (event) => {
      event.preventDefault();
      pick(value);
    });
    return item;
  }

  function open() {
    const query = input.value.trim().toLowerCase();
    const all = options();
    const matching = all.filter((value) => value.toLowerCase().includes(query));
    // Names that start with the query come first; the rest keep their order.
    matching.sort((a, b) => b.toLowerCase().startsWith(query) - a.toLowerCase().startsWith(query));
    shown = matching.slice(0, maxShown);
    if (!all.length || (shown.length === 1 && shown[0] === input.value)) {
      close();
      return;
    }
    const items = shown.map((value, n) => option(value, query, n));
    if (!shown.length) {
      const empty = document.createElement("li");
      empty.className = "combo__empty";
      empty.textContent = "No matches";
      items.push(empty);
    } else if (matching.length > maxShown) {
      const more = document.createElement("li");
      more.className = "combo__empty";
      more.textContent = `${matching.length - maxShown} more; keep typing to narrow`;
      items.push(more);
    }
    list.replaceChildren(...items);
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    active = -1;
  }

  input.addEventListener("input", open);
  input.addEventListener("focus", open);
  input.addEventListener("blur", close);
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) open();
      if (!shown.length) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      highlight((active + step + shown.length) % shown.length);
    } else if (event.key === "Enter" && !list.hidden && active >= 0) {
      event.preventDefault();
      pick(shown[active]);
    } else if (event.key === "Escape" && !list.hidden) {
      event.preventDefault();
      close();
    }
  });
}
