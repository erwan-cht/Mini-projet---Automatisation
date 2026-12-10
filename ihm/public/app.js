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
  const details = document.createElement("div");
  details.append(element("small", describe(scan)), element("p", scan.value, "value"));

  const remove = element("button", "Supprimer", "secondary");
  remove.type = "button";
  remove.addEventListener("click", () =>
    run(remove, async () => {
      await api.remove(scan.id);
      await refreshHistory();
    }),
  );

  const row = element("div", "", "row");
  row.append(details, remove);
  const item = document.createElement("li");
  item.append(row);
  return item;
}

async function refreshHistory() {
  const scans = await api.list();
  byId("history").replaceChildren(...scans.map(historyItem));
  byId("history-empty").hidden = scans.length > 0;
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

byId("refresh").addEventListener("click", (event) => run(event.currentTarget, refreshHistory));
run(byId("refresh"), refreshHistory);
