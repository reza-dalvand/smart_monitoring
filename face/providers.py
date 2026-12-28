import math

from django.conf import settings


class BaseFaceProvider:
    name = "base"
    def embed(self, image_path):
        raise NotImplementedError


class MockFaceProvider(BaseFaceProvider):
    name = "mock"
    def embed(self, image_path):
        return [1.0, 0.0, 0.0]


class InsightFaceProvider(BaseFaceProvider):
    name = "insightface"
    _app = None

    def _load(self):
        if self._app is None:
            from insightface.app import FaceAnalysis
            app = FaceAnalysis(name=settings.FACE_MODEL_NAME, root=settings.FACE_MODEL_ROOT)
            app.prepare(ctx_id=-1, det_size=(640, 640))
            InsightFaceProvider._app = app
        return self._app

    def embed(self, image_path):
        import cv2
        img = cv2.imread(str(image_path))
        faces = self._load().get(img)
        if not faces:
            return None
        return list(faces[0].normed_embedding)


def get_face_provider():
    if settings.FACE_MOCK:
        return MockFaceProvider()
    return InsightFaceProvider()


def cosine(a, b):
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0