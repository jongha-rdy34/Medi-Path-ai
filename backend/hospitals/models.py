"""Emergency rooms with realtime beds (T60). Written by the Flink job (pipeline/flink), read by
GET /api/emergency-rooms. New table only, approved in #30; no user data is stored here.

The Flink job upserts by hpid into the columns below (JDBC sink, table `emergency_rooms`), so a
column rename here must also change pipeline/flink/er_beds.sql.
"""

from django.db import models


class EmergencyRoom(models.Model):
    hpid = models.CharField(max_length=16, primary_key=True)  # NMC institution id
    name = models.CharField(max_length=200)
    level = models.CharField(max_length=50, null=True)  # dutyEmclsName
    sido = models.CharField(max_length=20)  # collection unit; sets the stale threshold
    address = models.CharField(max_length=300)
    phone = models.CharField(max_length=40, null=True)  # dutyTel1
    er_phone = models.CharField(max_length=40, null=True)  # dutyTel3
    lat = models.FloatField(null=True)  # the hospital's public location, never the user's
    lng = models.FloatField(null=True)
    beds_available = models.IntegerField(null=True)  # hvec; negative = overcrowded
    beds_total = models.IntegerField(null=True)  # hvs01
    pediatric_available = models.IntegerField(null=True)  # hv28
    bed_status = models.CharField(max_length=16)  # available | full | overcrowded | unknown
    ct = models.BooleanField(null=True)
    mri = models.BooleanField(null=True)
    angiography = models.BooleanField(null=True)
    ventilator = models.BooleanField(null=True)
    ambulance = models.BooleanField(null=True)
    bed_updated_at = models.DateTimeField(null=True)  # hvidate, when the hospital entered it
    collected_at = models.DateTimeField()  # when our producer fetched it

    class Meta:
        db_table = "emergency_rooms"
        indexes = (models.Index(fields=["lat", "lng"], name="emergency_rooms_lat_lng"),)
