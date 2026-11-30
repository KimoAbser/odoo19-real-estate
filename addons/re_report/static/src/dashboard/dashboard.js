import { Component, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatMonetary } from "@web/views/fields/formatters";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class ReDashboard extends Component {
    static template = "re_report.Dashboard";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ projectId: false, data: null });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("re.dashboard", "get_data", [this.state.projectId]);
    }

    async onProjectChange(ev) {
        this.state.projectId = parseInt(ev.target.value, 10) || false;
        await this.load();
    }

    money(value) {
        return formatMonetary(value || 0, { currencyId: this.state.data.currency_id });
    }

    percent(value) {
        return `${(value || 0).toFixed(1)}%`;
    }

    barWidth(value) {
        const highest = Math.max(1, ...this.state.data.monthly.map((row) => row.due));
        return `width: ${Math.round((100 * value) / highest)}%`;
    }

    openRecords(name, model, domain) {
        const scope = this.state.projectId ? [["project_id", "=", this.state.projectId]] : [];
        return this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: model,
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: [...scope, ...domain],
        });
    }

    openUnits(state) {
        const domain = state ? [["state", "=", state]] : [];
        return this.openRecords(_t("Units"), "re.unit", domain);
    }

    openContracts() {
        return this.openRecords(_t("Contracts"), "re.contract", [
            ["state", "in", ["active", "delivered", "closed"]],
        ]);
    }

    openPendingContracts() {
        return this.openRecords(_t("Contracts Waiting Approval"), "re.contract", [
            ["state", "=", "waiting"],
        ]);
    }

    openPendingReservations() {
        return this.openRecords(_t("Reservations Waiting Approval"), "re.reservation", [
            ["state", "=", "submitted"],
        ]);
    }

    openDue() {
        return this.openRecords(_t("Due Installments"), "re.installment", [
            ["cancelled", "=", false],
            ["due_date", "<=", this.state.data.today],
        ]);
    }

    openOverdue() {
        return this.openRecords(_t("Overdue Installments"), "re.installment", [
            ["is_overdue", "=", true],
        ]);
    }

    openReservation(id) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "re.reservation",
            res_id: id,
            views: [[false, "form"]],
        });
    }
}

registry.category("actions").add("re_report.dashboard", ReDashboard);
