from datetime import timedelta
from http import HTTPStatus
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from PIL import Image
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from posts.models import Comment, Follow

pytestmark = pytest.mark.django_db


def test_post_pagination_is_optional(client, post, post_2, another_post):
    response = client.get('/api/v1/posts/')
    assert response.status_code == HTTPStatus.OK
    assert [item['id'] for item in response.json()] == [
        post.pk, post_2.pk, another_post.pk
    ]
    response = client.get('/api/v1/posts/?limit=1&offset=1')
    data = response.json()
    assert set(data) == {'count', 'next', 'previous', 'results'}
    assert data['count'] == 3
    assert [item['id'] for item in data['results']] == [post_2.pk]
    assert data['next'] is not None
    assert data['previous'] is not None


def test_other_lists_remain_arrays_with_pagination_parameters(
    client, user_client, post, comment_1_post, group_1, follow_1
):
    for url in ('/api/v1/groups/', f'/api/v1/posts/{post.pk}/comments/'):
        assert isinstance(client.get(url + '?limit=1').json(), list)
    assert isinstance(user_client.get('/api/v1/follow/?limit=1').json(), list)


@pytest.mark.parametrize('method', ('get', 'post'))
def test_missing_comment_parent_returns_404(user_client, method):
    response = getattr(user_client, method)(
        '/api/v1/posts/999999/comments/', {'text': 'Comment'}
    )
    assert response.status_code == HTTPStatus.NOT_FOUND
    assert not Comment.objects.exists()


@pytest.mark.parametrize('method', ('get', 'put', 'patch', 'delete'))
def test_comment_is_inaccessible_under_another_post(
    user_client, post, another_post, comment_1_post, method
):
    response = getattr(user_client, method)(
        f'/api/v1/posts/{another_post.pk}/comments/{comment_1_post.pk}/',
        {'text': 'Changed'},
    )
    assert response.status_code == HTTPStatus.NOT_FOUND
    comment_1_post.refresh_from_db()
    assert comment_1_post.post == post
    assert comment_1_post.text == 'Коммент 1'


@pytest.mark.parametrize('method', ('put', 'patch'))
@pytest.mark.parametrize('resource', ('post', 'comment'))
def test_update_cannot_reassign_author_or_parent(
    user_client, user, another_user, post, another_post,
    comment_1_post, method, resource
):
    url = f'/api/v1/posts/{post.pk}/'
    if resource == 'comment':
        url += f'comments/{comment_1_post.pk}/'
    response = getattr(user_client, method)(
        url, {'text': 'Changed', 'author': another_user.username,
              'post': another_post.pk}, format='json',
    )
    assert response.status_code == HTTPStatus.OK
    assert response.json()['author'] == user.username
    obj = post if resource == 'post' else comment_1_post
    obj.refresh_from_db()
    assert obj.author == user
    assert obj.text == 'Changed'
    if resource == 'comment':
        assert obj.post == post
        assert response.json()['post'] == post.pk


@pytest.mark.parametrize('method', ('put', 'patch', 'delete'))
def test_post_owner_cannot_modify_another_users_comment(
    user_client, post, comment_2_post, method
):
    response = getattr(user_client, method)(
        f'/api/v1/posts/{post.pk}/comments/{comment_2_post.pk}/',
        {'text': 'Changed'},
    )
    assert response.status_code == HTTPStatus.FORBIDDEN
    comment_2_post.refresh_from_db()
    assert comment_2_post.text == 'Коммент 2'


@pytest.mark.parametrize('method', ('put', 'patch', 'delete'))
def test_groups_reject_updates(user_client, group_1, method):
    response = getattr(user_client, method)(
        f'/api/v1/groups/{group_1.pk}/', {'title': 'Changed'}
    )
    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
    group_1.refresh_from_db()
    assert group_1.title == 'Группа 1'


def test_follow_cannot_be_created_for_another_user(
    user_client, user, another_user, user_2
):
    response = user_client.post(
        '/api/v1/follow/',
        {'user': user_2.username, 'following': another_user.username},
    )
    assert response.status_code == HTTPStatus.CREATED
    assert response.json() == {
        'user': user.username, 'following': another_user.username
    }
    assert Follow.objects.get().user == user


def test_follow_unknown_user_is_a_field_error(user_client):
    response = user_client.post(
        '/api/v1/follow/', {'following': 'does-not-exist'}
    )
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert 'following' in response.json()
    assert not Follow.objects.exists()


def test_follow_search_does_not_expose_others_subscriptions(
    user_client, user, user_2, another_user
):
    Follow.objects.create(user=user, following=user_2)
    Follow.objects.create(user=user_2, following=another_user)
    response = user_client.get('/api/v1/follow/?search=another')
    assert response.json() == []
    response = user_client.get('/api/v1/follow/?search=testuser2')
    assert response.json() == [
        {'user': user.username, 'following': user_2.username}
    ]


def test_follow_pair_is_unique_in_database(follow_1):
    with pytest.raises(IntegrityError), transaction.atomic():
        Follow.objects.create(
            user=follow_1.user, following=follow_1.following
        )
    assert Follow.objects.count() == 1


@pytest.mark.parametrize('method', ('put', 'patch', 'delete'))
def test_follow_does_not_support_updates(user_client, follow_1, method):
    response = getattr(user_client, method)('/api/v1/follow/', {})
    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
    assert Follow.objects.filter(pk=follow_1.pk).exists()


def test_follow_has_no_detail_route(user_client, follow_1):
    response = user_client.get(f'/api/v1/follow/{follow_1.pk}/')
    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize('expired', (False, True))
def test_invalid_or_expired_jwt_cannot_access_resources(user, post, expired):
    token = 'invalid-jwt'
    if expired:
        access = AccessToken.for_user(user)
        access.set_exp(lifetime=timedelta(seconds=-1))
        token = str(access)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
    for url in ('/api/v1/posts/', '/api/v1/groups/', '/api/v1/follow/',
                f'/api/v1/posts/{post.pk}/comments/'):
        assert client.get(url).status_code == HTTPStatus.UNAUTHORIZED


def test_post_accepts_multipart_image(user_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    buffer = BytesIO()
    Image.new('RGB', (2, 2), color='white').save(buffer, format='PNG')
    image = SimpleUploadedFile(
        'example.png', buffer.getvalue(), content_type='image/png'
    )
    response = user_client.post(
        '/api/v1/posts/', {'text': 'Image post', 'image': image},
        format='multipart',
    )
    assert response.status_code == HTTPStatus.CREATED
    assert '/media/posts/' in response.json()['image']


def test_redoc_is_public(client):
    response = client.get('/redoc/')
    assert response.status_code == HTTPStatus.OK
    assert b"spec-url='/static/redoc.yaml'" in response.content
