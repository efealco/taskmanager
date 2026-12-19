from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsProjectMemberOrOwner(BasePermission):
    """Allow access only to project owners or members."""

    def has_object_permission(self, request, view, obj):
        # obj is a Project instance
        return obj.owner == request.user or request.user in obj.members.all()


class IsTaskProjectMember(BasePermission):
    """Allow access to task only if the user is a member of its project."""

    def has_object_permission(self, request, view, obj):
        # obj is a Task instance
        project = obj.project
        return project.owner == request.user or request.user in project.members.all()


class IsCommentAuthorOrReadOnly(BasePermission):
    """Allow comment authors to edit/delete; others can only read."""

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return obj.author == request.user
