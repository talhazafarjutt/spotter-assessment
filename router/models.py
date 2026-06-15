from django.db import models


class FuelStation(models.Model):
    opis_id = models.CharField(max_length=20)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    retail_price = models.FloatField()
    lat = models.FloatField()
    lon = models.FloatField()

    class Meta:
        indexes = [
            models.Index(fields=["lat", "lon"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"


class GeocodeCache(models.Model):
    query = models.CharField(max_length=255, unique=True)
    display_name = models.CharField(max_length=255)
    lat = models.FloatField()
    lon = models.FloatField()
