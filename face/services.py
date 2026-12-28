from django.conf import settings
from django.db import transaction
from django.utils import timezone

from common.validators import validate_image_file
from face.models import StudentReferencePhoto, AttendanceFaceCheck
from face.providers import get_face_provider, cosine


def reference_count(student):
    return StudentReferencePhoto.objects.filter(student=student, is_active=True).count()


def enroll_reference(*, student, file):
    validate_image_file(file)
    return StudentReferencePhoto.objects.create(student=student, image=file,
                                                original_name=file.name, size=file.size)


def on_finalize(submission):
    """اختیاری: فقط اگر FACE_ENABLED و عکس مرجع وجود دارد؛ رأی معلم را تغییر نمی‌دهد."""
    if not settings.FACE_ENABLED:
        return None
    if reference_count(submission.student) == 0:
        check, _ = AttendanceFaceCheck.objects.get_or_create(submission=submission)
        check.status = AttendanceFaceCheck.Status.SKIPPED
        check.detail = {"reason": "no_reference"}
        check.save()
        return check
    check, _ = AttendanceFaceCheck.objects.get_or_create(submission=submission)
    if check.status not in (AttendanceFaceCheck.Status.PENDING, AttendanceFaceCheck.Status.FAILED):
        check.status = AttendanceFaceCheck.Status.PENDING
        check.save(update_fields=["status", "updated_at"])
    return check


def claim_next():
    with transaction.atomic():
        check = AttendanceFaceCheck.objects.filter(status=AttendanceFaceCheck.Status.PENDING).order_by("created_at").first()
        if check is None:
            return None
        won = AttendanceFaceCheck.objects.filter(pk=check.pk, status=AttendanceFaceCheck.Status.PENDING).update(
            status=AttendanceFaceCheck.Status.RUNNING)
        if not won:
            return None
        return AttendanceFaceCheck.objects.select_related("submission__student").get(pk=check.pk)


def process(check):
    provider = get_face_provider()
    try:
        refs = StudentReferencePhoto.objects.filter(student=check.submission.student, is_active=True)
        ref_embeds = [provider.embed(r.image.path) for r in refs]
        ref_embeds = [e for e in ref_embeds if e]
        best = 0.0
        for img in check.submission.images.all():
            emb = provider.embed(img.image.path)
            for re_ in ref_embeds:
                best = max(best, cosine(emb, re_))
        check.best_score = round(best, 4)
        check.matched = best >= settings.FACE_MATCH_THRESHOLD
        check.status = AttendanceFaceCheck.Status.DONE
        check.detail = {"references": len(ref_embeds), "images": check.submission.images.count()}
        check.error = ""
    except Exception as e:
        check.status = AttendanceFaceCheck.Status.FAILED
        check.error = str(e)[:1000]
    check.processed_at = timezone.now()
    check.save()


def process_pending():
    n = 0
    while True:
        check = claim_next()
        if check is None:
            break
        process(check)
        n += 1
    return n