# Built-in modules
import csv
import json
import logging
import sys
from logging import getLogger
from pathlib import Path
from typing import TypedDict

# Third-party modules
# CLI creation framework
import click


class AnsiColorFormatter(logging.Formatter):
    """Helps formatting console phrases with colors.
    Credits: https://medium.com/@kamilmatejuk/inside-python-colorful-logging-ad3a74442cc6
    """

    def format(self, record: logging.LogRecord):
        no_style = "\033[0m"
        bold = "\033[91m"
        grey = "\033[90m"
        yellow = "\033[93m"
        red = "\033[31m"
        red_light = "\033[91m"
        start_style = {
            "DEBUG": grey,
            "INFO": no_style,
            "WARNING": yellow,
            "ERROR": red,
            "CRITICAL": red_light + bold,
        }.get(record.levelname, no_style)
        end_style = no_style
        return f"{start_style}{super().format(record)}{end_style}"


# Global logger object
LOGGER = getLogger(__name__)

# Enable raw JSON validation when jsonschema is available in the current Python environment.
try:
    from jsonschema import ValidationError, validate

    LOGGER.debug("JSON schema validation available on this installation")

    CAN_CHECK_SCHEMA = True
except ImportError as e:
    LOGGER.critical(
        f"Module 'jsonschema' not found. Source data JSON schema validation will not be available. ({e})"
    )
    CAN_CHECK_SCHEMA = False
    sys.exit(1)

# Name of the JSON file containing raw weekly salary data by branch and employee.
RAW_TIMESHEETS_DATA: str = (
    "employes-data.json"  # previously: "employes-data-6ab4f4869d438034200738.json"
)
# Name of the JSON Schema validation file
DATA_JSON_SCHEMA: str = "employes-data.schema.json"
SUPPORTED_OUTPUT_FORMATS: list[str] = ["json", "csv"]


# Typings of the in-memory statistics database (a deep dictionary)
class InputEmployee(TypedDict):
    name: str
    job: str
    hourly_rate: int
    weekly_hours_worked: int
    contract_hours: int


class Employee(InputEmployee):
    monthly_salary: float


class SalaryStatistics(TypedDict):
    average_salary: float
    max_salary: float
    min_salary: float
    employee_count: int


class BranchStatistics(TypedDict):
    employees: list[Employee]
    statistics: SalaryStatistics


class GroupStatistics(TypedDict):
    branches: dict[str, BranchStatistics]
    statistics: SalaryStatistics


def validate_json_data(data: dict, jsonschema_filename: str) -> bool:
    """Validate JSON dictionary data against a JSON Schema.

    Args:
        data (dict): Data from a JSON object that has not yet been validated.
        jsonschema_filename (str): Name of the JSON Schema file to use.

    Returns:
        bool: True if the dictionary is valid, False otherwise.
    """
    try:
        with open(jsonschema_filename) as f:
            json_schema = json.load(f)
    except OSError as e:
        LOGGER.error(
            f"Could not open JSON schema file {jsonschema_filename}. Validation is impossible. ({e})"
        )
        return False

    try:
        LOGGER.debug(
            f"Validating JSON schema of imported JSON against {jsonschema_filename}"
        )
        validate(instance=data, schema=json_schema)
        return True
    except ValidationError as e:
        LOGGER.error("❌ Validation error detected:")
        LOGGER.error(f"Message: {e.message}")
        LOGGER.error(
            f"Location in JSON: {' -> '.join(str(p) for p in e.absolute_path)}"
        )
        return False


def generate_statistics(json_filename: str) -> GroupStatistics | None:
    """Generate and return statistics from the provided JSON file.

    Args:
        json_filename (str): JSON salary file for the group, its branches, and employees.

    Returns:
        GroupStatistics: JSON data enriched with statistics.
        None: If the file cannot be opened or validation fails.
    """
    LOGGER.debug("Generating statistics")
    try:
        with open(json_filename, "r") as f:
            timesheets_data: dict[str, list[InputEmployee]] = json.load(f)
            LOGGER.debug(f"Read and parsed {json_filename}")
    except OSError as e:
        LOGGER.error(f"Could not load file: {json_filename} (Details: {e})")
        return None

    if CAN_CHECK_SCHEMA and not validate_json_data(timesheets_data, DATA_JSON_SCHEMA):
        LOGGER.error("Data file validation failed. Stopping statistical processing.")
        return None

    LOGGER.debug("Summing salaries & averages globally...")
    branches: dict[str, BranchStatistics] = {}
    for branch, source_employees in timesheets_data.items():
        monthly_payroll = 0
        average_monthly_salary = 0
        maximum_monthly_salary = 0
        minimum_monthly_salary = 999999
        employees: list[Employee] = []
        for employee in source_employees:
            LOGGER.debug(f"Studying {branch} > {employee['name']}")
            LOGGER.debug("Base weekly salary...")
            base_weekly_salary = employee["hourly_rate"] * employee["contract_hours"]
            LOGGER.debug("Base weekly salary with extra hours...")
            overtime_weekly_salary = (
                employee["hourly_rate"]
                * 1.5
                * (employee["weekly_hours_worked"] - employee["contract_hours"])
            )
            LOGGER.debug("Monthly salary...")
            monthly_salary = (base_weekly_salary + overtime_weekly_salary) * 4
            employees.append(
                {
                    "name": employee["name"],
                    "job": employee["job"],
                    "hourly_rate": employee["hourly_rate"],
                    "weekly_hours_worked": employee["weekly_hours_worked"],
                    "contract_hours": employee["contract_hours"],
                    "monthly_salary": monthly_salary,
                }
            )
            LOGGER.debug("Min/max salary re-ranking")
            monthly_payroll += monthly_salary
            maximum_monthly_salary = max(maximum_monthly_salary, monthly_salary)
            minimum_monthly_salary = min(minimum_monthly_salary, monthly_salary)
        average_monthly_salary = monthly_payroll / len(employees)

        branches[branch] = {
            "employees": employees,
            "statistics": {
                "average_salary": average_monthly_salary,
                "max_salary": maximum_monthly_salary,
                "min_salary": minimum_monthly_salary,
                "employee_count": len(employees),
            },
        }

    group_average_salary_acc = 0
    group_minimum_salary = 99999999
    group_maximum_salary = 0
    employee_count = 0

    for branch_data in branches.values():
        LOGGER.debug("Per branch summing...")
        branch_statistics = branch_data["statistics"]
        group_average_salary_acc += branch_statistics["average_salary"]
        group_minimum_salary = min(
            group_minimum_salary, branch_statistics["min_salary"]
        )
        group_maximum_salary = max(
            group_maximum_salary, branch_statistics["max_salary"]
        )
        employee_count += branch_statistics["employee_count"]

    branch_count = len(branches)
    group_statistics: SalaryStatistics = {
        "average_salary": group_average_salary_acc / branch_count,
        "min_salary": group_minimum_salary,
        "max_salary": group_maximum_salary,
        "employee_count": employee_count,
    }
    LOGGER.debug(f"{branch_count} branches processed")

    return {"branches": branches, "statistics": group_statistics}


def print_bar() -> None:
    """Print a horizontal bar."""
    LOGGER.info("=" * 70)


def print_employees_salaries(employees: list[Employee]) -> None:
    """Print employee names, jobs, and monthly salaries in columns.

    Args:
        employees (list[Employee]): Employee dictionaries containing job, name, and monthly_salary.
    """
    for employee in employees:
        LOGGER.info(
            f"{employee['name'].ljust(15)} | {employee['job'].ljust(20)}| Monthly salary: {employee['monthly_salary']:.2f}EUR"
        )


def print_hr_statistics(stats: SalaryStatistics, entity: str) -> None:
    """Print HR statistics for a block of statistical data.

    Args:
        stats (SalaryStatistics): Statistical data containing salary and employee count values.
        entity (str): Name of the entity.
    """
    print_bar()
    LOGGER.info("")
    LOGGER.info(f"Statistiques des salaires pour {entity}:")
    LOGGER.info(f"Salaire moyen: {stats['average_salary']:.2f}EUR")
    LOGGER.info(f"Salaire le plus élevé: {stats['max_salary']:.2f}EUR")
    LOGGER.info(f"Salaire le plus bas: {stats['min_salary']:.2f}EUR")
    LOGGER.info(f"Nombre d'employés: {stats['employee_count']}")
    LOGGER.info("")
    print_bar()


def print_group_statistics(group_data: GroupStatistics) -> None:
    """Print statistics for the entire group.

    Args:
        group_data (GroupStatistics): Nested salary and statistics data for the group and its branches.
    """
    LOGGER.info("Groupe")
    LOGGER.info("")
    print_hr_statistics(group_data["statistics"], "le groupe")
    LOGGER.info("")

    for branch_name, branch_data in group_data["branches"].items():
        LOGGER.info(f"Entreprise: {branch_name}")
        LOGGER.info("")
        print_employees_salaries(branch_data["employees"])
        LOGGER.info("")
        print_hr_statistics(branch_data["statistics"], f"l'entreprise {branch_name}")


def generate_json_summary(group_stats: GroupStatistics, output_filename: str) -> None:
    """Write summary into JSON file

    Args:
        group_stats (dict): Pre-generated summary deep dictionary
        output_filename (str): Name of the file to write JSON to
    """
    LOGGER.debug("Writing JSON summary")
    try:
        with open(output_filename, "w+") as fp:
            json.dump(group_stats, fp)
    except OSError as e:
        LOGGER.error(f"Error: {e}")
        LOGGER.critical(f"Could not write JSON summary to {output_filename}")
        sys.exit(1)
    LOGGER.info(f"Wrote JSON summary to {output_filename}")


def personalize_csv_filename(csv_filename: str, personalization: str) -> str:
    """Make a pre-suffix to a CSV filename

    Example: "company.csv" with personalization="branch" gives "company.branch.csv"

    Args:
        csv_filename (str): The input file name
        personalization (str): The pre-suffix to add to

    Returns:
        str: csv_filename with .csv prefixed with personalization
    """
    return csv_filename.replace(".csv", f".{personalization.strip().lower()}.csv")


def generate_csv_summary(group_stats: GroupStatistics, output_filename: str) -> None:
    """Write summary into CSV files (*.group.csv and *.employees.csv)

    Args:
        group_stats (dict): Pre-generated summary deep dictionary
        output_filename (str): Root name of the files to write CSV to
    """

    LOGGER.debug("Writing group-wide CSV")
    group_wide_csv_filename = personalize_csv_filename(output_filename, "group")
    try:
        with open(group_wide_csv_filename, "w") as csvfile:
            writer = csv.writer(
                csvfile, delimiter=";", quotechar="|", quoting=csv.QUOTE_MINIMAL
            )
            writer.writerow(["branch"] + list(group_stats["statistics"]))
            writer.writerow(["group"] + list(group_stats["statistics"].values()))
            for branch, branch_all_data in group_stats["branches"].items():
                writer.writerow([branch] + list(branch_all_data["statistics"].values()))
    except csv.Error as e:
        LOGGER.error(f"{e}")
        LOGGER.critical(f"Could not write to {group_wide_csv_filename}")
    LOGGER.info(f"Wrote {group_wide_csv_filename}")

    LOGGER.debug("Writing per-employee salaries CSV")
    employees_csv_filename = personalize_csv_filename(output_filename, "employees")
    try:
        with open(employees_csv_filename, "w") as csvfile:
            writer = csv.writer(
                csvfile, delimiter=";", quotechar="|", quoting=csv.QUOTE_MINIMAL
            )
            wrote_header = False
            for branch, branch_all_data in group_stats["branches"].items():
                for branch_employee in branch_all_data["employees"]:
                    if not wrote_header:
                        writer.writerow(["branch"] + list(branch_employee))
                        wrote_header = True
                    writer.writerow([branch] + list(branch_employee.values()))
    except csv.Error as e:
        LOGGER.error(f"{e}")
        LOGGER.critical(f"Could not write to {employees_csv_filename}")
    LOGGER.info(f"Wrote {employees_csv_filename}")


def setup_logger(quiet: bool, verbose: bool) -> None:
    """Set up program-wide logger style & level.

    Args:
        quiet (bool): True if should be quiet
        verbose (bool): True if should be verbose
    """
    handler = logging.StreamHandler()
    formatter = AnsiColorFormatter("{message}", style="{")
    handler.setFormatter(formatter)

    if quiet:
        LOGGER.setLevel(logging.ERROR)
        handler.setLevel(logging.ERROR)
    elif verbose:
        LOGGER.setLevel(logging.DEBUG)
        handler.setLevel(logging.DEBUG)
    else:
        LOGGER.setLevel(logging.INFO)
        handler.setLevel(logging.INFO)
    LOGGER.addHandler(handler)


def show_in_streamlit(json_db: str) -> None:
    """Launch this script as a Streamlit app."""
    LOGGER.critical("Faites Ctrl+C pour quitter !")
    try:
        import streamlit as st
    except ImportError as e:
        LOGGER.error(f"{e}")
        LOGGER.critical("Could not import streamlit. Aborting.")
        sys.exit(1)

    LOGGER.debug("Running streamlit from an internal call.")
    script_path = str(Path(__file__).resolve())
    sys.argv[:] = [script_path, json_db]
    st.App(script_path).run()


def filter_df(df: list[Employee], query: str) -> list[Employee]:
    """Filter employees according to query found in employee or job fields (case insensitive)

    Args:
        df (list[Employee]): List of employees
        query (str): any string

    Returns:
        list([Employee]): A filtered list of employees
    """
    if not query:
        return df
    lq = query.lower()
    return [
        employee
        for employee in df
        if lq in employee["name"].lower() or lq in employee["job"].lower()
    ]


def render_streamlit_app() -> None:
    """Render salary statistics in the active Streamlit session."""
    try:
        import streamlit as st
    except ImportError as e:
        LOGGER.error(f"{e}")
        LOGGER.critical("Could not import streamlit. Aborting.")
        sys.exit(1)

    # Piping the JSON database, with a statistics-computing pass, into Streamlit
    script_args = sys.argv[1:]
    if script_args and script_args[0] == "--":
        script_args = script_args[1:]
    json_db = script_args[0] if script_args else RAW_TIMESHEETS_DATA
    group_stats = generate_statistics(json_db)
    if group_stats is None:
        st.error(f"Could not load or validate salary data from {json_db}.")
        return

    # UI Building
    # Title
    st.title("Statistiques salariales du groupe")

    # Shared search bar, across all tables, seeking in name and job fields among employees
    search_query = st.text_input(
        "Recherche dans toutes les tables",
        placeholder="Taper un nom propre ou nom de poste",
    )

    # Top-level group metrics
    group_metrics = group_stats["statistics"]
    group_columns = st.columns(4)
    group_columns[0].metric("Salaire moyen", f"{group_metrics['average_salary']:.2f} €")
    group_columns[1].metric("Salaire maximum", f"{group_metrics['max_salary']:.2f} €")
    group_columns[2].metric("Salaire minimum", f"{group_metrics['min_salary']:.2f} €")
    group_columns[3].metric("Employés", group_metrics["employee_count"])

    # Per branch statistics
    for branch_name, branch_data in group_stats["branches"].items():
        with st.expander(branch_name, expanded=True, width="stretch"):
            branch_metrics = branch_data["statistics"]
            branch_columns = st.columns(4)
            branch_columns[0].metric(
                "Salaire moyen", f"{branch_metrics['average_salary']:.2f} €"
            )
            branch_columns[1].metric(
                "Salaire maximum", f"{branch_metrics['max_salary']} €"
            )
            branch_columns[2].metric(
                "Salaire minimum", f"{branch_metrics['min_salary']} €"
            )
            branch_columns[3].metric("Employés", branch_metrics["employee_count"])
            st.dataframe(
                filter_df(branch_data["employees"], search_query),
                hide_index=True,
                width="stretch",
            )


@click.command(
    help="Salary statistics generator",
    short_help="Salary statistics",
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.argument(
    "json_db",
    default=RAW_TIMESHEETS_DATA,
    help="Name of the raw JSON database",
)
@click.option(
    "-q",
    "--quiet",
    is_flag=True,
    help="Do not display anything on standard output",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="Display maximum information",
)
@click.option(
    "-o",
    "--output-filename",
    default="",
    help="If provided, export a file in JSON or CSV format based on the extension.",
)
@click.option("-s", "--streamlit", is_flag=True, help="Show results in Streamlit")
def generate_statistics_cli(
    json_db: str,
    quiet: bool = False,
    verbose: bool = False,
    output_filename: str = "",
    streamlit: bool = False,
):
    """Generate salary statistics from a JSON database on the command line.

    Args:
        json_db (str): The database file path.
        quiet (bool): Whether to avoid printing much on the standard output.
        verbose (bool): Whether to print much details (debug..) on the standard output.
        output_filename (str): A .json or .csv file name where to write the summary.
        streamlit (bool): Whether to open a Streamlit builtin server and show a web page representing the data.
    """

    setup_logger(quiet, verbose)
    group_stats = generate_statistics(json_db)
    if group_stats is None:
        LOGGER.critical(f"Empty file or unable to open: {json_db}")
        sys.exit(1)
    output_format = ""
    if output_filename:
        if "." in output_filename:
            output_format = output_filename.split(".")[-1].lower().strip()
            if output_format not in SUPPORTED_OUTPUT_FORMATS:
                LOGGER.critical(
                    f"Format de sortie non supporté: {output_format}. (vs. {SUPPORTED_OUTPUT_FORMATS})"
                )
                sys.exit(1)
        else:
            LOGGER.critical("Cannot guess output format from filename extension.")
            sys.exit(1)
    if streamlit:
        show_in_streamlit(json_db)
    elif not output_format:
        if quiet:
            LOGGER.critical(
                "No output format given, but asked to be quiet. Doing nothing."
            )
            sys.exit(1)
        else:
            print_group_statistics(group_stats)
    elif output_format == "json":
        generate_json_summary(group_stats, output_filename)
    elif output_format == "csv":
        generate_csv_summary(group_stats, output_filename)


def is_running_in_streamlit() -> bool:
    """Service provider to the streamlit runner to avoid multiple runtimes"""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
    except ImportError:
        return False
    return get_script_run_ctx(suppress_warning=True) is not None


if __name__ == "__main__":
    # Do not allow double running of this script as a streamlit app
    if is_running_in_streamlit():
        render_streamlit_app()
    else:
        generate_statistics_cli()
