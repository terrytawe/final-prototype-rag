// Numbers lists of selects that have no id, so every list id is unique.
let made = 0;

/**
 * A themed dropdown in place of a native select, whose open menu the browser draws in its own
 * style and pages cannot restyle.
 *
 * The select stays in the page, hidden, as the source of truth: its value, options, data
 * attributes and change events work as before, so code that reads or sets `select.value` needs
 * no change. Follows the WAI-ARIA select-only combobox pattern: Enter, Space or the arrow keys
 * open the list, the arrows move, Enter or Space picks, Escape closes, a letter jumps to the
 * next option starting with it.
 *
 * @param {HTMLSelectElement} select A select with its options already added.
 * @returns {HTMLElement} The wrapper to put in the page where the select belongs.
 */
export function selectbox(select) {
  made += 1;
  const wrapper = document.createElement("div");
  wrapper.className = "select-box";
  const button = document.createElement("button");
  button.type = "button";
  button.className = "field select-box__button";
  if (select.id) button.id = `${select.id}-button`;
  button.setAttribute("role", "combobox");
  button.setAttribute("aria-haspopup", "listbox");
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-label", select.getAttribute("aria-label") ?? "");
  const text = document.createElement("span");
  text.className = "select-box__value";
  button.append(text);
  const list = document.createElement("ul");
  list.id = `${select.id || `select-${made}`}-list`;
  list.className = "combo__list select-box__list";
  list.setAttribute("role", "listbox");
  list.hidden = true;
  button.setAttribute("aria-controls", list.id);

  // The select keeps its place in the DOM after the button, so a field message added after it
  // lands under the button; it is hidden from people and from the tab order.
  select.classList.add("select-box__native");
  select.tabIndex = -1;
  select.setAttribute("aria-hidden", "true");
  select.replaceWith(wrapper);
  wrapper.append(button, list, select);

  let active = -1;

  function render() {
    const chosen = select.selectedOptions[0];
    text.textContent = chosen?.textContent ?? "";
    button.classList.toggle("is-placeholder", !select.value);
  }

  // Setting select.value in code must update the button too, without a change event.
  const native = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  Object.defineProperty(select, "value", {
    get() {
      return native.get.call(this);
    },
    set(value) {
      native.set.call(this, value);
      render();
    },
  });

  function options() {
    return [...select.options];
  }

  function renderList() {
    list.replaceChildren(
      ...options().map((option, n) => {
        const item = document.createElement("li");
        item.id = `${list.id}-${n}`;
        item.className = "combo__option select-box__option";
        item.classList.toggle("is-active", n === active);
        item.classList.toggle("is-placeholder", option.value === "");
        item.setAttribute("role", "option");
        item.setAttribute("aria-selected", String(option.selected));
        item.textContent = option.textContent;
        // mousedown, not click: it fires before the button loses focus and closes the list.
        item.addEventListener("mousedown", (event) => {
          event.preventDefault();
          pick(n);
        });
        return item;
      }),
    );
    if (active >= 0) {
      button.setAttribute("aria-activedescendant", `${list.id}-${active}`);
      list.children[active].scrollIntoView({ block: "nearest" });
    } else {
      button.removeAttribute("aria-activedescendant");
    }
  }

  function open() {
    active = select.selectedIndex;
    list.hidden = false;
    button.setAttribute("aria-expanded", "true");
    renderList();
  }

  function close() {
    list.hidden = true;
    button.setAttribute("aria-expanded", "false");
    button.removeAttribute("aria-activedescendant");
    active = -1;
  }

  function pick(index) {
    const changed = index !== select.selectedIndex;
    select.selectedIndex = index;
    render();
    close();
    if (changed) select.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function move(index) {
    active = Math.max(0, Math.min(options().length - 1, index));
    renderList();
  }

  button.addEventListener("mousedown", (event) => {
    event.preventDefault();
    button.focus();
    if (list.hidden) open();
    else close();
  });
  button.addEventListener("blur", close);
  button.addEventListener("keydown", (event) => {
    const count = options().length;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) open();
      else move(active + (event.key === "ArrowDown" ? 1 : -1));
    } else if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      if (list.hidden) open();
      move(event.key === "Home" ? 0 : count - 1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (list.hidden) open();
      else if (active >= 0) pick(active);
    } else if (event.key === "Escape" && !list.hidden) {
      event.preventDefault();
      close();
    } else if (event.key === "Tab" && !list.hidden) {
      close();
    } else if (event.key.length === 1 && /\S/.test(event.key)) {
      const letter = event.key.toLowerCase();
      const from = list.hidden ? select.selectedIndex : active;
      const all = options();
      for (let step = 1; step <= count; step++) {
        const n = (from + step) % count;
        if (all[n].textContent.trim().toLowerCase().startsWith(letter)) {
          if (list.hidden) pick(n);
          else move(n);
          break;
        }
      }
    }
  });

  // Field messages and focus go to the select, which people never see; pass both on.
  select.addEventListener("focus", () => button.focus());
  new MutationObserver(() => {
    for (const name of ["aria-invalid", "aria-describedby"]) {
      const value = select.getAttribute(name);
      if (value === null) button.removeAttribute(name);
      else button.setAttribute(name, value);
    }
  }).observe(select, { attributes: true, attributeFilter: ["aria-invalid", "aria-describedby"] });

  render();
  return wrapper;
}
