# Modules builtin
import json
import logging
import sys
from logging import getLogger
from typing import TypedDict

# Modules tiers
# Framework de création d'outil CLI
import click


class AnsiColorFormatter(logging.Formatter):
    """Credits: https://medium.com/@kamilmatejuk/inside-python-colorful-logging-ad3a74442cc6"""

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


LOGGER = getLogger(__name__)

# On permet la validation du JSON brut si le module jsonschema est bien dans l'environnement Python courant.
try:
    from jsonschema import ValidationError, validate

    LOGGER.debug("JSON schema validation available on this installation")

    CAN_CHECK_SCHEMA = True
except ImportError as e:
    LOGGER.critical(
        f"Module 'jsonschema' non trouvé. Il n'y aura pas de validation de schéma JSON des données source. ({e})"
    )
    CAN_CHECK_SCHEMA = False
    sys.exit(1)

import csv

# Nom du fichier JSON avec données brutes de salaire hebdomaire par filiale et employé.
DONNEES_IMPUTATIONS_BRUT: str = (
    "employes-data.json"  # anciennement: "employes-data-6ab4f4869d438034200738.json"
)
# Nom du fichier de validation JSONSchema
DONNEES_JSONSCHEMA: str = "employes-data.schema.json"
SUPPORTED_OUTPUT_FORMATS: list[str] = ["json", "csv"]


class InputEmployee(TypedDict):
    name: str
    job: str
    hourly_rate: int
    weekly_hours_worked: int
    contract_hours: int


class Employee(InputEmployee):
    salaire_mensuel: float


class SalaryStatistics(TypedDict):
    salaire_moyen: float
    salaire_max: float
    salaire_min: float
    nb_employes: int


class BranchStatistics(TypedDict):
    imputations: list[Employee]
    statistiques: SalaryStatistics


class GroupStatistics(TypedDict):
    filiales: dict[str, BranchStatistics]
    statistiques: SalaryStatistics


def validate_json_data(data: dict, jsonschema_filename: str) -> bool:
    """Valide les données d'un dictionnaire issu de JSON selon un JSON Schema.

    Args:
        data (dict): Données d'un JSON non encore validé.
        jsonschema_filename (dict): Nom de fichier du schéma JSON à utiliser.

    Returns:
        bool: True si le dictionnaire est valide, False avec des explications autrement.
    """
    try:
        with open(jsonschema_filename) as f:
            json_schema = json.load(f)
    except OSError as e:
        LOGGER.error(
            f"Impossible d'ouvrir le fichier de schéma JSON {jsonschema_filename}. Validation impossible. ({e})"
        )
        return False

    try:
        LOGGER.debug(
            f"Validating JSON schema of imported JSON against {jsonschema_filename}"
        )
        validate(instance=data, schema=json_schema)
        return True
    except ValidationError as e:
        LOGGER.error("❌ Erreur de validation détectée :")
        LOGGER.error(f"Message : {e.message}")
        LOGGER.error(
            f"Emplacement dans le JSON : {' -> '.join(str(p) for p in e.absolute_path)}"
        )
        return False


def generate_statistics(json_filename: str) -> GroupStatistics | None:
    """Génère et retourne des statistiques à partir du fichier JSON fourni.

    Args:
        json_filename (str): Fichier JSON de salaires pour le groupe, ses filiales et employées.

    Returns:
        GroupStatistics: Les données du JSON enrichies de statistiques.
        None: Si le fichier ne peut pas être ouvert ou si sa validation échoue.
    """
    LOGGER.debug("Generating statistics")
    try:
        with open(json_filename, "r") as f:
            donnees_imputation: dict[str, list[InputEmployee]] = json.load(f)
            LOGGER.debug(f"Read and parsed {json_filename}")
    except OSError as e:
        LOGGER.error(f"Could not load file: {json_filename} (Details: {e})")
        return None

    if CAN_CHECK_SCHEMA and not validate_json_data(
        donnees_imputation, DONNEES_JSONSCHEMA
    ):
        LOGGER.error(
            "Echec de validation du fichier de données. Abandon du travail statistique."
        )
        return None

    LOGGER.debug("Summing salaries & averages globally...")
    filiales: dict[str, BranchStatistics] = {}
    for filiale, employes_source in donnees_imputation.items():
        masse_salariale_mensuelle = 0
        salaire_mensuel_moyen = 0
        salaire_mensuel_maximum = 0
        salaire_mensuel_minimum = 999999
        employes: list[Employee] = []
        for employe in employes_source:
            salaire_hebdomadaire_hors_heures_sup = (
                employe["hourly_rate"] * employe["contract_hours"]
            )
            extra_hebdomadaire_heures_sup = (
                employe["hourly_rate"]
                * 1.5
                * (employe["weekly_hours_worked"] - employe["contract_hours"])
            )
            salaire_mensuel = (
                salaire_hebdomadaire_hors_heures_sup + extra_hebdomadaire_heures_sup
            ) * 4
            employes.append(
                {
                    "name": employe["name"],
                    "job": employe["job"],
                    "hourly_rate": employe["hourly_rate"],
                    "weekly_hours_worked": employe["weekly_hours_worked"],
                    "contract_hours": employe["contract_hours"],
                    "salaire_mensuel": salaire_mensuel,
                }
            )
            masse_salariale_mensuelle += salaire_mensuel
            salaire_mensuel_maximum = max(salaire_mensuel_maximum, salaire_mensuel)
            salaire_mensuel_minimum = min(salaire_mensuel_minimum, salaire_mensuel)
        salaire_mensuel_moyen = masse_salariale_mensuelle / (len(employes))

        filiales[filiale] = {
            "imputations": employes,
            "statistiques": {
                "salaire_moyen": salaire_mensuel_moyen,
                "salaire_max": salaire_mensuel_maximum,
                "salaire_min": salaire_mensuel_minimum,
                "nb_employes": len(employes),
            },
        }

    salaire_moyen_groupe_acc = 0
    salaire_minimum_groupe = 99999999
    salaire_maximum_groupe = 0
    nb_employes = 0

    for donnees_filiale in filiales.values():
        LOGGER.debug("Per branch summing...")
        statistiques_filiale = donnees_filiale["statistiques"]
        salaire_moyen_groupe_acc += statistiques_filiale["salaire_moyen"]
        salaire_minimum_groupe = min(
            salaire_minimum_groupe, statistiques_filiale["salaire_min"]
        )
        salaire_maximum_groupe = max(
            salaire_maximum_groupe, statistiques_filiale["salaire_max"]
        )
        nb_employes += statistiques_filiale["nb_employes"]

    nb_filiales = len(filiales)
    statistiques_groupe: SalaryStatistics = {
        "salaire_moyen": salaire_moyen_groupe_acc / nb_filiales,
        "salaire_min": salaire_minimum_groupe,
        "salaire_max": salaire_maximum_groupe,
        "nb_employes": nb_employes,
    }
    LOGGER.debug(f"{nb_filiales} branches processed")

    return {"filiales": filiales, "statistiques": statistiques_groupe}


def print_bar() -> None:
    """Affiche une barre horizontale"""
    LOGGER.info("=" * 70)


def print_employees_salaries(employes: list[Employee]) -> None:
    """Affiche en colonnes le nom, poste, salaire mensuel d'un bloc d'employés.

    Args:
        employes (list[dict]): Liste de dictionnaires d'employés, chacun ayant pour clé "job", "name", "salaire_mensuel".
    """
    for employe in employes:
        LOGGER.info(
            f"{employe['name'].ljust(15)} | {employe['job'].ljust(20)}| Salaire mensuel: {employe['salaire_mensuel']:.2f}€"
        )


def print_hr_statistics(stats: SalaryStatistics, entite: str) -> None:
    """Affiche les statistiques RH d'un bloc de données statistiques.

    Args:
        stats (dict): Bloc de données statistiques, avec les clés "salaire_moyen", "salaire_max", "salaire_min", "nb_employes".
        entite (str): Nom du groupe de l'entité, commençant par un déterminant le/la/l'.
    """
    print_bar()
    LOGGER.info("")
    LOGGER.info(f"Statistiques des salaires pour {entite}:")
    LOGGER.info(f"Salaire moyen: {stats['salaire_moyen']:.2f}€")
    LOGGER.info(f"Salaire le plus élevé: {stats['salaire_max']:.2f}€")
    LOGGER.info(f"Salaire le plus bas: {stats['salaire_min']:.2f}€")
    LOGGER.info(f"Nombre d'employés: {stats['nb_employes']}")
    LOGGER.info("")
    print_bar()


def print_group_statistics(donnees_groupe: GroupStatistics) -> None:
    """Affiche les statistiques de tout le groupe.

    Args:
        donnees_groupe (dict): Dictionnaire profond des salaires & statistiques du groupe et ses filiales.
    """
    LOGGER.info("Groupe")
    LOGGER.info("")
    print_hr_statistics(donnees_groupe["statistiques"], "le groupe")
    LOGGER.info("")

    for nom_filiale, donnees_filiale in donnees_groupe["filiales"].items():
        LOGGER.info(f"Entreprise: {nom_filiale}")
        LOGGER.info("")
        print_employees_salaries(donnees_filiale["imputations"])
        LOGGER.info("")
        print_hr_statistics(
            donnees_filiale["statistiques"], f"l'entreprise {nom_filiale}"
        )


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
            writer.writerow(["filiale"] + list(group_stats["statistiques"]))
            writer.writerow(["groupe"] + list(group_stats["statistiques"].values()))
            for filiale, filiale_all_data in group_stats["filiales"].items():
                writer.writerow(
                    [filiale] + list(filiale_all_data["statistiques"].values())
                )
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
            for filiale, filiale_all_data in group_stats["filiales"].items():
                for filiale_employee in filiale_all_data["imputations"]:
                    if not wrote_header:
                        writer.writerow(["filiale"] + list(filiale_employee))
                    writer.writerow([filiale] + list(filiale_employee.values()))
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


@click.command(
    help="Générateur de statistiques de salaires",
    short_help="Statistiques de salaires",
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.argument(
    "json_db",
    default=DONNEES_IMPUTATIONS_BRUT,
    help="Nom de la base de données brutes JSON",
)
@click.option(
    "-q",
    "--quiet",
    is_flag=True,
    help="Ne rien afficher en sortie standard",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="Afficher le maximum d'informations",
)
@click.option(
    "-o",
    "--output-filename",
    default="",
    help="Si fourni, exporte un fichier en format JSON ou CSV (selon extension).",
)
def generate_statistics_cli(
    json_db: str,
    quiet: bool = False,
    verbose: bool = False,
    output_filename: str = "",
):
    setup_logger(quiet, verbose)
    """Génère des statistiques salariales sur une base de données JSON"""
    group_stats = generate_statistics(json_db)
    if group_stats is None:
        LOGGER.critical(f"Fichier vide ou ouverture impossible: {json_db}")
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
    if not output_format:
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


if __name__ == "__main__":
    generate_statistics_cli()
