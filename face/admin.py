from django.contrib import admin

from face.models import AttendanceFaceCheck, StudentReferencePhoto

admin.site.register(StudentReferencePhoto)
admin.site.register(AttendanceFaceCheck)