import { apiRequest } from "./api.js";

const expenseDialog = document.getElementById("expense-dialog");
const expenseForm = document.getElementById("expense-form");
const expenseTitle = document.getElementById("expense-dialog-title");
const ownerField = document.getElementById("owner-field");

const deleteDialog = document.getElementById("delete-dialog");
const deleteForm = document.getElementById("delete-form");

const editButton = document.getElementById("edit-expense");
const deleteButton = document.getElementById("delete-expense");

function openExpenseForm(editing) {
    expenseForm.reset();
    expenseForm.querySelector(".form-error").textContent = "";
    expenseTitle.textContent = editing ? "Edit expense" : "Add expense";

    ownerField.hidden = editing;
    expenseForm.elements.user_id.disabled = editing;

    if (editing) {
        expenseForm.dataset.editUrl = editButton.dataset.url;
        expenseForm.elements.amount.value = editButton.dataset.amount;
        expenseForm.elements.category.value = editButton.dataset.category;
        expenseForm.elements.note.value = editButton.dataset.note;
    } else {
        delete expenseForm.dataset.editUrl;
    }

    expenseDialog.showModal();
}

document.getElementById("add-expense").addEventListener("click", () => {
    openExpenseForm(false);
});

editButton?.addEventListener("click", () => {
    openExpenseForm(true);
});

deleteButton?.addEventListener("click", () => {
    deleteForm.querySelector(".form-error").textContent = "";
    document.getElementById("delete-description").textContent =
        `Delete “${deleteButton.dataset.label}”? This cannot be undone.`;
    deleteDialog.showModal();
});

for (const button of document.querySelectorAll("[data-cancel]")) {
    button.addEventListener("click", () => button.closest("dialog").close());
}

// Keep the dialog open while its request is in progress.
for (const dialog of [expenseDialog, deleteDialog]) {
    dialog.addEventListener("cancel", (event) => {
        if (dialog.querySelector("form").getAttribute("aria-busy") === "true") {
            event.preventDefault();
        }
    });
}

function handleSubmit(form, submit) {
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (form.getAttribute("aria-busy") === "true") return;

        const errorMessage = form.querySelector(".form-error");
        const buttons = form.querySelectorAll("button");

        errorMessage.textContent = "";
        form.setAttribute("aria-busy", "true");
        for (const button of buttons) button.disabled = true;

        try {
            await submit();
        } catch (error) {
            errorMessage.textContent = error.message;
        } finally {
            form.removeAttribute("aria-busy");
            for (const button of buttons) button.disabled = false;
        }
    });
}

handleSubmit(expenseForm, async () => {
    const fields = expenseForm.elements;
    const data = {
        amount: fields.amount.value,
        category: fields.category.value.trim(),
        note: fields.note.value.trim() || null,
    };

    if (expenseForm.dataset.editUrl) {
        await apiRequest(expenseForm.dataset.editUrl, "PATCH", data);
        expenseDialog.close();
        window.location.reload();
        return;
    }

    // A decimal string preserves the exact integer ID that the user typed.
    data.user_id = fields.user_id.value;
    await apiRequest(expenseForm.dataset.createUrl, "POST", data);
    expenseDialog.close();
    window.location.assign(expenseForm.dataset.homeUrl);
});

handleSubmit(deleteForm, async () => {
    await apiRequest(deleteButton.dataset.url, "DELETE");
    deleteDialog.close();
    window.location.assign(expenseForm.dataset.homeUrl);
});