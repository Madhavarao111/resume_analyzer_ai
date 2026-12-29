const byId = id => document.getElementById(id);
const form = byId("analyzer");
const file = byId("file");
const drop = byId("drop");
const resume = byId("resume");
const job = byId("job");
const errorBox = byId("error");
const submit = form.querySelector("button[type=submit]");
const sample = "Backend Developer\n\nWe’re looking for a developer to build reliable REST APIs in Python and Flask. You’ll design SQL queries, run automated tests and deploy services with Docker on AWS.\n\nShare an example of how you improved service performance or reliability.";

function updateFields() {
  byId("resume-count").textContent = resume.value.length.toLocaleString("en-US");
  byId("job-count").textContent = job.value.length.toLocaleString("en-US");
  byId("sample").hidden = job.value !== "";
  byId("file-name").textContent = file.files[0]?.name || "Drag & drop your resume here";
  byId("browse-label").textContent = file.files.length ? "Change file" : "Browse files";
}

function pasteMode(enabled) {
  file.disabled = drop.hidden = byId("paste-label").hidden = enabled;
  resume.disabled = byId("resume-editor").hidden = byId("upload-label").hidden = !enabled;
}

function showError(message) {
  errorBox.hidden = false;
  errorBox.textContent = message;
  errorBox.scrollIntoView({block: "nearest"});
}

function validateFile() {
  const selected = file.files[0];
  if (!selected) return;
  if (!/\.(pdf|docx|txt)$/i.test(selected.name) || selected.size > 5 * 1024 * 1024) {
    file.value = "";
    showError("Choose a PDF, DOCX or TXT file up to 5 MB.");
  } else {
    errorBox.hidden = true;
  }
  updateFields();
}

byId("switch-mode").onclick = () => {
  pasteMode(resume.disabled);
  errorBox.hidden = true;
  if (!resume.disabled) resume.focus();
};
byId("sample").onclick = () => {
  job.value = sample;
  updateFields();
  job.focus();
};
form.addEventListener("input", updateFields);
file.addEventListener("change", validateFile);
drop.ondragover = event => {
  event.preventDefault();
  drop.classList.add("dragging");
};
drop.ondragleave = () => drop.classList.remove("dragging");
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove("dragging");
  if (event.dataTransfer.files.length !== 1) return showError("Drop one resume at a time.");
  file.files = event.dataTransfer.files;
  validateFile();
};

form.onsubmit = event => {
  if ((!file.disabled && !file.files.length) || (!resume.disabled && !resume.value.trim()) || !job.value.trim()) {
    event.preventDefault();
    showError("Add your resume and the job description to continue.");
    return;
  }
  submit.disabled = true;
  submit.querySelector("span").textContent = "Analyzing…";
};
pasteMode(Boolean(resume.value));
window.addEventListener("pageshow", () => {
  submit.disabled = false;
  submit.querySelector("span").textContent = "Analyze resume";
  updateFields();
});
