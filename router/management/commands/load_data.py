import csv

from django.conf import settings
from django.core.management.base import BaseCommand

from router.models import FuelStation


class Command(BaseCommand):
    help = "Load fuel stations from the CSV and attach city coordinates"

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(settings.DATA_DIR / "fuel-prices.csv"))

    def handle(self, *args, **options):
        cities = self.load_cities()
        self.stdout.write(f"Loaded {len(cities)} city coordinates")

        FuelStation.objects.all().delete()

        created = 0
        skipped = 0
        stations = []
        with open(options["file"], encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                city = row["City"].strip()
                state = row["State"].strip().upper()
                coords = cities.get((city.lower(), state))
                if not coords:
                    skipped += 1
                    continue
                try:
                    price = float(row["Retail Price"])
                except (ValueError, KeyError):
                    skipped += 1
                    continue
                stations.append(FuelStation(
                    opis_id=row.get("OPIS Truckstop ID", "").strip(),
                    name=row.get("Truckstop Name", "").strip(),
                    address=row.get("Address", "").strip(),
                    city=city,
                    state=state,
                    retail_price=price,
                    lat=coords[0],
                    lon=coords[1],
                ))
                created += 1

        FuelStation.objects.bulk_create(stations, batch_size=1000)
        self.stdout.write(self.style.SUCCESS(f"Imported {created} stations, skipped {skipped}"))

    def load_cities(self):
        cities = {}
        with open(settings.DATA_DIR / "us_cities.csv", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                cities[(row["city"].lower(), row["state"].upper())] = (
                    float(row["lat"]),
                    float(row["lon"]),
                )
        return cities
