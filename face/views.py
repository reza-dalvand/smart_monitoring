from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from common.access import student_required
from face import services
from face.models import StudentReferencePhoto


@student_required
def reference_list(request):
    photos = StudentReferencePhoto.objects.filter(student=request.user, is_active=True)
    return render(request, "face/references.html", {"photos": photos, "enabled": settings.FACE_ENABLED})


@student_required
@require_POST
def reference_add(request):
    for f in request.FILES.getlist("images"):
        try:
            services.enroll_reference(student=request.user, file=f)
        except Exception as e:
            messages.error(request, str(e))
    messages.success(request, "عکس‌های مرجع ثبت شدند.")
    return redirect("face:references")


@login_required
def image_view(request, pk):
    photo = get_object_or_404(StudentReferencePhoto, pk=pk)
    if photo.student_id != request.user.id and not request.user.is_superuser:
        raise PermissionDenied
    resp = FileResponse(photo.image.open("rb"))
    resp["X-Content-Type-Options"] = "nosniff"
    return resp