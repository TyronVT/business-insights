from app.features.report_types.base import ReportTypePlugin
from app.features.report_types.financial.build import build_record
from app.features.report_types.financial.dashboard import build_dashboard
from app.features.report_types.financial.fields import EVIDENCE, FIELDS, REQUIREMENTS
from app.features.report_types.financial.model import FinancialRecord
from app.features.report_types.financial.table import TABLE
from app.features.reports.models import ReportType

PLUGIN = ReportTypePlugin(
    report_type=ReportType.FINANCIAL,
    label="a financial report",
    fields=FIELDS,
    requirements=REQUIREMENTS,
    evidence=EVIDENCE,
    model=FinancialRecord,
    build_record=build_record,
    build_dashboard=build_dashboard,
    table=TABLE,
)
