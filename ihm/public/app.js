// Affichage uniquement. Le contenu d'un QR code est une donnée non fiable :
// il n'est inséré dans la page qu'avec textContent, jamais en HTML.
import { checkFile, checkValue, createApi, origin, typeLabel, webLink } from "./api.js";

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
  const type = byId("result-type");
  type.textContent = typeLabel(scan.type);
  type.dataset.type = scan.type;
  byId("result-origin").textContent = origin(scan);
  const value = byId("result-value");
  value.textContent = scan.value;
  value.dataset.type = scan.type;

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

/** Étiquette de type, origine et date d'un scan. */
function metaLine(scan) {
  const badge = element("span", typeLabel(scan.type), "badge");
  badge.dataset.type = scan.type;
  const line = element("div", "", "meta");
  line.append(badge, element("small", origin(scan)));
  return line;
}

function historyItem(scan) {
  const item = document.createElement("li");
  const details = element("div", "", "details");
  const value = element("p", scan.value, "value");
  value.dataset.type = scan.type;
  details.append(metaLine(scan), value);

  const edit = button("Modifier", () => item.replaceChildren(editForm(scan)));
  const remove = button("Supprimer", () =>
    run(remove, async () => {
      await api.remove(scan.id);
      byId("result").hidden = true;
      await refreshHistory();
    }),
  );

  remove.className = "danger";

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
  const form = element("form", "", "edit-form");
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
  const actions = element("div", "", "actions");
  actions.append(cancel, save);
  form.append(metaLine(scan), input, actions);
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

// Zone d'envoi : affiche le fichier choisi et réagit au glisser-déposer.
const fileInput = byId("file");
const dropzone = fileInput.closest(".dropzone");
const fileHint = byId("file-name").textContent;

function showFileName() {
  const file = fileInput.files[0];
  byId("file-name").textContent = file ? file.name : fileHint;
  dropzone.classList.toggle("filled", Boolean(file));
}

fileInput.addEventListener("change", showFileName);
// L'événement "reset" précède la remise à zéro des champs.
byId("form-image").addEventListener("reset", () => setTimeout(showFileName));
for (const name of ["dragenter", "dragleave", "drop"]) {
  fileInput.addEventListener(name, () => dropzone.classList.toggle("over", name === "dragenter"));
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
