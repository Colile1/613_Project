# routes.py : the JSON API as data - one table per HTTP method
# Shared by the local HTTP server (http_handler.py) and the in-browser edition
# (ui/browser), so both editions run exactly the same endpoint functions.

from ui.server import api_read, api_write, api_sessions, api_query, api_reference, api_tools, api_lab, api_checks, api_work

# Safe everywhere: these only touch the visitor's own session database.
SHARED_GET = {
    "/api/status": api_read.status, "/api/extract": api_read.extract,
    "/api/ingest": api_read.ingest_view, "/api/transform": api_read.transform_view,
    "/api/warehouse": api_read.warehouse_view, "/api/analytics": api_read.analytics_view,
    "/api/card": api_read.card, "/api/files": api_read.files, "/api/file": api_read.file,
    "/api/threshold": api_reference.threshold_view, "/api/reference": api_reference.reference,
    "/api/evaluation": api_lab.evaluation_view, "/api/lab/scenarios": api_lab.scenarios,
    "/api/sessions": api_sessions.sessions, "/api/prefs": api_sessions.prefs,
    "/api/sessions/export": api_sessions.export_session,
    "/api/sql/schema": api_query.schema, "/api/sql/profile": api_query.profile,
    "/api/sql/export": api_query.export, "/api/sql/saved": api_query.saved,
    "/api/checks": api_checks.list_checks, "/api/checks/open": api_checks.open_check, "/api/checks/case": api_checks.case_view, "/api/checks/tuning": api_checks.tuning_view, "/api/checks/export": api_checks.export,
    "/api/work": api_work.save,
}
SHARED_POST = {
    "/api/sim/start": api_write.sim_start, "/api/sim/stop": api_write.sim_stop, "/api/sim/speed": api_write.sim_speed,
    "/api/sim/reset": api_write.sim_reset, "/api/sim/advance": api_write.sim_advance,
    "/api/sim/burst": api_write.sim_burst, "/api/sim/config": api_write.sim_config,
    "/api/transform/policy": api_write.transform_policy, "/api/lab/run": api_lab.run_scenario,
    "/api/prefs": api_sessions.save_prefs, "/api/sessions/new": api_sessions.new_session,
    "/api/sessions/switch": api_sessions.switch_session, "/api/sessions/rename": api_sessions.rename_session,
    "/api/sessions/delete": api_sessions.delete_session,
    "/api/sql/query": api_query.run, "/api/sql/save": api_query.save, "/api/sql/delete": api_query.delete,
    "/api/sql/view": api_query.save_view, "/api/sql/view/delete": api_query.delete_view,
    "/api/checks/preview": api_checks.preview, "/api/checks/import": api_checks.import_file, "/api/checks/sample": api_checks.import_sample,
    "/api/checks/decide": api_checks.decide, "/api/checks/settings": api_checks.save_settings, "/api/checks/delete": api_checks.delete,
    "/api/work": api_work.open_work,
}

# Local machine only: these start processes, write project files or reach Azure.
LOCAL_GET = {
    "/api/azure": api_read.azure, "/api/cosmos": api_read.cosmos,
    "/api/tools": api_tools.info, "/api/tools/todo": api_tools.todo, "/api/tools/log": api_tools.log,
    "/api/azure/settings": api_tools.settings, "/api/azure/cost-log": api_tools.cost_entries,
    "/api/transform/files-preview": api_tools.files_preview,
}
LOCAL_POST = {
    "/api/azure/producer": api_write.azure_producer, "/api/azure/install": api_write.azure_install,
    "/api/azure/stop": api_write.azure_stop, "/api/export/powerbi": api_write.export_powerbi,
    "/api/sessions/backup": api_sessions.backup,
    "/api/tools/study": api_tools.run_study, "/api/tools/cards": api_tools.regenerate_cards, "/api/tools/reload-cards": api_tools.reload_cards,
    "/api/tools/diagram": api_tools.diagram, "/api/tools/screenshots": api_tools.screenshots,
    "/api/tools/todo/set": api_tools.todo_set, "/api/tools/todo/add": api_tools.todo_add, "/api/tools/log/add": api_tools.log_add,
    "/api/tools/restore": api_tools.restore, "/api/tools/import": api_tools.import_session,
    "/api/azure/settings": api_tools.save_settings, "/api/azure/login": api_tools.login, "/api/azure/deploy": api_tools.deploy,
    "/api/azure/fetch-connection": api_tools.fetch_connection, "/api/azure/install-package": api_tools.install_package,
    "/api/azure/cost-log/add": api_tools.cost_add, "/api/azure/cost-log/delete": api_tools.cost_delete,
    "/api/azure/cost-log/write-doc": api_tools.cost_write_doc, "/api/transform/files-apply": api_tools.files_apply,
}

GET_ROUTES = {**SHARED_GET, **LOCAL_GET}
POST_ROUTES = {**SHARED_POST, **LOCAL_POST}
