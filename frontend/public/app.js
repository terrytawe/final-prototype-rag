import { detailOf, request, sessionEnded } from "./api.js";
import { initAdmin, resetAdmin } from "./admin.js";


const healthRetryMs = 10_000;
const narrowScreen = window.matchMedia("(max-width: 760px)");

const element = (id) => document.getElementById(id);

const signInView = element("sign-in-view");
const signInLink = element("sign-in-link");
const signInError = element("sign-in-error");
const appView = element("app-view");
const sidebar = element("sidebar");
const sidebarOpen = element("sidebar-open");
const sidebarClose = element("sidebar-close");
const conversationSearch = element("conversation-search");
const newConversation = element("new-conversation");
const conversationList = element("conversation-list");
const groupHead = document.querySelector(".conversation-group__head");
const profile = document.querySelector(".profile");
const profileButton = element("profile-button");
const profileMenu = element("profile-menu");
const profileUser = element("profile-user");
const avatarInitials = element("avatar-initials");
const signOut = element("sign-out");
const chat = element("chat");
const messageStream = element("message-stream");
const serviceNotice = element("service-notice");
const composer = element("composer");
const questionInput = element("question");
const sendButton = element("send");
const sessionDialog = element("session-dialog");
const sessionSignIn = element("session-sign-in");

const templates = {
  question: element("question-template"),
  answer: element("answer-template"),
  source: element("source-template"),
  error: element("error-template"),
  conversation: element("conversation-template"),
};

const state = {
  user: null,
  ready: false,
  busy: false,
  conversations: [],
  currentId: null,
  nextId: 1,
  healthTimer: null,
};

function sentence(text) {
  const capitalised = text.charAt(0).toUpperCase() + text.slice(1);
  return /[.!?]$/.test(capitalised) ? capitalised : `${capitalised}.`;
}

function cloneTemplate(template) {
  return template.content.firstElementChild.cloneNode(true);
}

function showSignIn(message) {
  stopHealthChecks();
  resetAdmin();
  state.user = null;
  state.busy = false;
  state.conversations = [];
  state.currentId = null;
  setProfileMenu(false);
  appView.hidden = true;
  if (sessionDialog.open) sessionDialog.close();
  signInView.hidden = false;
  signInError.textContent = message ?? "";
  signInError.hidden = !message;
  signInLink.focus();
}

/** Cover the app with a sign-in dialog that cannot be dismissed; the page underneath goes inert. */
function endSession() {
  if (!state.user || sessionDialog.open) return;
  stopHealthChecks();
  state.user = null;
  setProfileMenu(false);
  for (const open of document.querySelectorAll("dialog[open]")) open.close();
  sessionDialog.showModal();
  sessionSignIn.focus();
}

function showApp(user) {
  state.user = user;
  signInView.hidden = true;
  appView.hidden = false;
  avatarInitials.textContent = user.slice(0, 2);
  profileUser.textContent = user;
  setSidebar(!narrowScreen.matches);
  startNewConversation();
  checkHealth();
  initAdmin();
}

async function checkHealth() {
  stopHealthChecks();
  const { status, body } = await request("/api/health");
  state.ready = status === 200 && body?.ready === true;
  serviceNotice.hidden = state.ready;
  updateComposer();

  if (!state.ready && state.user) {
    state.healthTimer = setTimeout(checkHealth, healthRetryMs);
  }
}

function stopHealthChecks() {
  clearTimeout(state.healthTimer);
  state.healthTimer = null;
}

function updateComposer() {
  const enabled = state.ready && !state.busy;
  questionInput.disabled = !enabled;
  sendButton.disabled = !enabled;
}

function setSidebar(open) {
  sidebar.hidden = !open;
  sidebarOpen.hidden = open;
}

function setProfileMenu(open) {
  profileMenu.hidden = !open;
  profileButton.setAttribute("aria-expanded", String(open));
}

function currentConversation() {
  return state.conversations.find((conversation) => conversation.id === state.currentId) ?? null;
}

function startNewConversation() {
  state.currentId = null;
  renderCurrentConversation();
  renderConversationList();
}

function openConversation(id) {
  state.currentId = id;
  renderCurrentConversation();
  renderConversationList();
  if (narrowScreen.matches) setSidebar(false);
}

function ensureConversation(question) {
  let conversation = currentConversation();
  if (!conversation) {
    conversation = { id: state.nextId++, title: question, turns: [] };
    state.conversations.unshift(conversation);
    state.currentId = conversation.id;
    renderConversationList();
  }
  return conversation;
}

function renderConversationList() {
  const filter = conversationSearch.value.trim().toLowerCase();
  const items = state.conversations
    .filter((conversation) => conversation.title.toLowerCase().includes(filter))
    .map((conversation) => {
      const item = cloneTemplate(templates.conversation);
      const button = item.querySelector(".conversation-item");
      button.textContent = conversation.title;
      button.title = conversation.title;
      if (conversation.id === state.currentId) button.setAttribute("aria-current", "true");
      button.addEventListener("click", () => openConversation(conversation.id));
      return item;
    });
  conversationList.replaceChildren(...items);
}

function messageItem(template, text) {
  const item = cloneTemplate(template);
  item.querySelector(".message__text").textContent = text;
  return item;
}

function answerItem(outcome) {
  const item = cloneTemplate(templates.answer);
  const text = item.querySelector(".message__text");

  if (outcome.kind === "pending") {
    item.classList.add("is-pending");
    text.textContent = "Searching your documents…";
    return item;
  }

  text.textContent = outcome.text;
  const names = [...new Set(outcome.sources.map((source) => source.document_name))];
  if (names.length > 0) {
    const list = item.querySelector(".sources__list");
    for (const name of names) {
      const source = cloneTemplate(templates.source);
      source.querySelector(".source__document").textContent = name;
      list.append(source);
    }
    item.querySelector(".sources").hidden = false;
  }
  return item;
}

function renderTurn(turn) {
  const reply = turn.outcome.kind === "error"
    ? messageItem(templates.error, turn.outcome.text)
    : answerItem(turn.outcome);
  return [messageItem(templates.question, turn.question), reply];
}

function renderCurrentConversation() {
  const conversation = currentConversation();
  messageStream.replaceChildren(...(conversation?.turns.flatMap(renderTurn) ?? []));
  chat.classList.toggle("is-empty", !conversation);
  messageStream.scrollTop = messageStream.scrollHeight;
}

function renderIfCurrent(conversation) {
  if (conversation.id === state.currentId) renderCurrentConversation();
}

function askErrorMessage(status, body) {
  if (status === 0) return "The web server could not be reached.";
  if (status === 403) return "You hold no permissions that reach any documents.";
  return sentence(detailOf(body) ?? `something went wrong (status ${status})`);
}

async function ask(question) {
  const conversation = ensureConversation(question);
  const turn = { question, outcome: { kind: "pending" } };
  conversation.turns.push(turn);
  state.busy = true;
  updateComposer();
  renderIfCurrent(conversation);

  const { status, body } = await request("/api/ask", { method: "POST", body: { question } });
  state.busy = false;

  if (status === 401) return;

  turn.outcome = status === 200
    ? { kind: "answer", text: body.answer, sources: body.sources ?? [] }
    : { kind: "error", text: askErrorMessage(status, body) };
  renderIfCurrent(conversation);

  // An unreachable or unready backend pauses the composer until it recovers.
  if ([0, 502, 503, 504].includes(status)) {
    checkHealth();
  } else {
    updateComposer();
    questionInput.focus();
  }
}

// Ending the Keycloak session too means the next sign-in asks for a password again.
signOut.addEventListener("click", async () => {
  const { body } = await request("/api/sign-out", { method: "POST" });
  if (typeof body?.redirect === "string") {
    window.location.assign(body.redirect);
  } else {
    showSignIn();
  }
});

window.addEventListener(sessionEnded, endSession);
// Escape would otherwise close the dialog and expose a page that can no longer reach the API.
// Chrome lets a second Escape through regardless, so a close while the app shows reopens it.
sessionDialog.addEventListener("cancel", (event) => event.preventDefault());
sessionDialog.addEventListener("close", () => {
  if (!state.user && !appView.hidden) sessionDialog.showModal();
});

composer.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question || !state.ready || state.busy) return;
  questionInput.value = "";
  ask(question);
});

newConversation.addEventListener("click", () => {
  startNewConversation();
  if (narrowScreen.matches) setSidebar(false);
  if (!questionInput.disabled) questionInput.focus();
});

conversationSearch.addEventListener("input", renderConversationList);

groupHead.addEventListener("click", () => {
  const expanded = groupHead.getAttribute("aria-expanded") === "true";
  groupHead.setAttribute("aria-expanded", String(!expanded));
  conversationList.hidden = expanded;
});

sidebarClose.addEventListener("click", () => setSidebar(false));
sidebarOpen.addEventListener("click", () => setSidebar(true));
narrowScreen.addEventListener("change", (event) => {
  if (state.user) setSidebar(!event.matches);
});

profileButton.addEventListener("click", () => setProfileMenu(profileMenu.hidden));
document.addEventListener("click", (event) => {
  if (!profileMenu.hidden && !profile.contains(event.target)) setProfileMenu(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setProfileMenu(false);
});

const signInMessages = {
  failed: "Sign-in did not complete. Try again.",
  unavailable: "The sign-in service could not be reached. Try again shortly.",
};
const signInOutcome = new URLSearchParams(window.location.search).get("sign-in");
if (signInOutcome) history.replaceState(null, "", window.location.pathname);

const session = await request("/api/session");
if (session.status === 200) {
  showApp(session.body.user);
} else {
  showSignIn(session.status === 0
    ? "The web server could not be reached."
    : signInMessages[signInOutcome]);
}