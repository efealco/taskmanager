import factory
from django.contrib.auth import get_user_model
from factory.django import DjangoModelFactory

from apps.tasks.models import Comment, Project, Task

User = get_user_model()


class UserFactory(DjangoModelFactory):
    class Meta:
        model = User

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    username = factory.Sequence(lambda n: f"user{n}")

    @classmethod
    def _after_postgeneration(cls, instance, create, results=None):
        """The password hook saves explicitly, so skip factory_boy's deprecated implicit save."""

    @factory.post_generation
    def password(obj, create, extracted, **kwargs):  # noqa: N805 (factory_boy hook signature)
        obj.set_password(extracted or "password123")
        if create:
            obj.save(update_fields=["password"])


class ProjectFactory(DjangoModelFactory):
    class Meta:
        model = Project

    name = factory.Sequence(lambda n: f"Project {n}")
    description = factory.Faker("paragraph")
    owner = factory.SubFactory(UserFactory)


class TaskFactory(DjangoModelFactory):
    class Meta:
        model = Task

    title = factory.Sequence(lambda n: f"Task {n}")
    description = factory.Faker("sentence")
    project = factory.SubFactory(ProjectFactory)
    created_by = factory.SubFactory(UserFactory)
    priority = Task.Priority.MEDIUM
    status = Task.Status.TODO


class CommentFactory(DjangoModelFactory):
    class Meta:
        model = Comment

    task = factory.SubFactory(TaskFactory)
    author = factory.SubFactory(UserFactory)
    body = factory.Faker("sentence")
