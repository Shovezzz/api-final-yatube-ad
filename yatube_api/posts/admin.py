from django.contrib import admin

from .models import Comment, Follow, Group, Post


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('id', 'text', 'author', 'group', 'pub_date')
    search_fields = ('text', 'author__username')
    list_filter = ('group', 'pub_date')


admin.site.register(Group)
admin.site.register(Comment)
admin.site.register(Follow)
