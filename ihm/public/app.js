// Affichage uniquement. Le contenu d'un QR code est une donnée non fiable :
// il n'est inséré dans la page qu'avec textContent, jamais en HTML.
import { checkFile, checkValue, createApi, describe, webLink } from "./api.js";

const api = createApi();
const byId = (id) => document.getElementById(id);

function showMessage(text, isError = false) {
  const message = byId("message");
  message.textContent = text;
  message.classList.toggle("error", isError);
  if (isError) message.scrollIntoView({ block: "nearest" });
}

function showResult(scan) {
  byId("result").hidden = false;
  byId("result-type").textContent = describe(scan);
  byId("result-value").textContent = scan.value;

  const link = byId("result-link");
  const url = webLink(scan.value);
  link.hidden = url === null;
  if (url) link.href = url;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function historyItem(scan) {
  const item = document.createElement("li");
  const details = document.createElement("div");
  details.append(element("small", describe(scan)), element("p", scan.value, "value"));

  const edit = button("Modifier", () => item.replaceChildren(editForm(scan)));
  const remove = button("Supprimer", () =>
    run(remove, async () => {
      await api.remove(scan.id);
      byId("result").hidden = true;
      await refreshHistory();
    }),
  );

  const actions = element("div", "", "actions");
  actions.append(edit, remove);
  const row = element("div", "", "row");
  row.append(details, actions);
  item.append(row);
  return item;
}

function button(label, onClick) {
  const node = element("button", label, "secondary");
  node.type = "button";
  node.addEventListener("click", onClick);
  return node;
}

/** Remplace une ligne de l'historique par la saisie de la nouvelle valeur. */
function editForm(scan) {
  const form = document.createElement("form");
  const input = element("textarea", scan.value);
  input.rows = 3;
  input.maxLength = 2000;
  input.setAttribute("aria-label", "Nouvelle valeur");

  const save = element("button", "Enregistrer");
  save.type = "submit";
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const problem = checkValue(input.value);
    if (problem) {
      showMessage(problem, true);
      return;
    }
    run(save, async () => {
      await api.update(scan.id, { type: scan.type, value: input.value });
      byId("result").hidden = true;
      await refreshHistory();
    });
  });

  const cancel = button("Annuler", () => run(cancel, refreshHistory));
  form.append(element("small", describe(scan)), input, save, cancel);
  return form;
}

async function refreshHistory() {
  const q = byId("search-q").value;
  const type = byId("search-type").value;
  const scans = await api.list({ q, type });
  byId("history").replaceChildren(...scans.map(historyItem));

  const empty = byId("history-empty");
  empty.textContent = q || type ? "Aucun scan ne correspond." : "Aucun scan enregistré.";
  empty.hidden = scans.length > 0;
}

/** Exécute une action en bloquant le bouton et en affichant les erreurs. */
async function run(button, action) {
  button.disabled = true;
  showMessage("");
  try {
    await action();
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    button.disabled = false;
  }
}

function onSubmit(formId, check, send) {
  byId(formId).addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const problem = check();
    if (problem) {
      showMessage(problem, true);
      return;
    }
    run(form.querySelector("button"), async () => {
      byId("result").hidden = true;
      showResult(await send());
      form.reset();
      await refreshHistory();
    });
  });
}

onSubmit(
  "form-image",
  () => checkFile(byId("file").files[0]),
  () => api.scanImage(byId("file").files[0]),
);
onSubmit(
  "form-value",
  () => checkValue(byId("value").value),
  () => api.scanValue(byId("value").value),
);

byId("form-search").addEventListener("submit", (event) => {
  event.preventDefault();
  run(event.currentTarget.querySelector("button"), refreshHistory);
});
byId("refresh").addEventListener("click", (event) => run(event.currentTarget, refreshHistory));
run(byId("refresh"), refreshHistory);
