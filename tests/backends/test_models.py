import datetime

import pytest
import time_machine

from canaille.app import models


def test_model_comparison(testclient, backend):
    """Test that model instances can be compared for equality."""
    foo1 = models.User(
        user_name="foo",
        family_name="foo",
        formatted_name="foo",
    )
    backend.save(foo1)
    backend.reload(foo1)
    bar = models.User(
        user_name="bar",
        family_name="bar",
        formatted_name="bar",
    )
    backend.save(bar)
    backend.reload(bar)
    foo2 = backend.get(models.User, id=foo1.id)

    assert foo1 == foo2
    assert foo1 != bar

    backend.delete(foo1)
    backend.delete(bar)


def test_model_lifecycle(testclient, backend):
    """Test that models can be created, saved, reloaded, and deleted."""
    user = models.User(
        user_name="user_name",
        family_name="family_name",
        formatted_name="formatted_name",
    )

    assert not user.id
    assert not backend.query(models.User)
    assert not backend.query(models.User, id=user.id)
    assert not backend.query(models.User, id="invalid")
    assert not backend.get(models.User, id=user.id)

    backend.save(user)
    backend.reload(user)

    assert backend.query(models.User) == [user]
    assert backend.query(models.User, id=user.id) == [user]
    assert not backend.query(models.User, id="invalid")
    assert backend.get(models.User, id=user.id) == user

    user.family_name = "new_family_name"

    assert user.family_name == "new_family_name"

    backend.reload(user)

    assert user.family_name == "family_name"

    backend.delete(user)

    assert not backend.query(models.User, id=user.id)
    assert not backend.get(models.User, id=user.id)

    backend.delete(user)


def test_model_attribute_edition(testclient, backend):
    """Test that model attributes can be modified and persisted."""
    user = models.User(
        user_name="user_name",
        family_name="family_name",
        formatted_name="formatted_name",
        display_name="display_name",
        emails=["email1@user.test", "email2@user.test"],
    )
    backend.save(user)

    assert user.user_name == "user_name"
    assert user.family_name == "family_name"
    assert user.emails == ["email1@user.test", "email2@user.test"]

    user = backend.get(models.User, id=user.id)
    assert user.user_name == "user_name"
    assert user.family_name == "family_name"
    assert user.emails == ["email1@user.test", "email2@user.test"]

    user.family_name = "new_family_name"
    user.emails = ["email1@user.test"]
    backend.save(user)

    assert user.family_name == "new_family_name"
    assert user.emails == ["email1@user.test"]

    user = backend.get(models.User, id=user.id)
    assert user.family_name == "new_family_name"
    assert user.emails == ["email1@user.test"]

    user.display_name = ""
    assert not user.display_name

    backend.save(user)
    assert not user.display_name

    backend.delete(user)


def test_model_indexation(testclient, backend):
    """Test that models can be queried by different attributes and indexes are updated."""
    user = models.User(
        user_name="user_name",
        family_name="family_name",
        formatted_name="formatted_name",
        emails=["email1@user.test", "email2@user.test"],
    )
    backend.save(user)
    backend.reload(user)

    assert backend.get(models.User, family_name="family_name") == user
    assert not backend.get(models.User, family_name="new_family_name")
    assert backend.get(models.User, emails=["email1@user.test"]) == user
    assert backend.get(models.User, emails=["email2@user.test"]) == user
    assert not backend.get(models.User, emails=["email3@user.test"])

    user.family_name = "new_family_name"
    user.emails = ["email2@user.test"]

    backend.save(user)
    backend.reload(user)

    assert not backend.get(models.User, family_name="family_name")
    assert backend.get(models.User, family_name="new_family_name") == user
    assert not backend.get(models.User, emails=["email1@user.test"])
    assert backend.get(models.User, emails=["email2@user.test"]) == user
    assert not backend.get(models.User, emails=["email3@user.test"])

    backend.delete(user)

    assert not backend.get(models.User, family_name="family_name")
    assert not backend.get(models.User, family_name="new_family_name")
    assert not backend.get(models.User, emails=["email1@user.test"])
    assert not backend.get(models.User, emails=["email2@user.test"])
    assert not backend.get(models.User, emails=["email3@user.test"])


def test_count(testclient, user, backend):
    """Test that count returns the number of matching entries."""
    assert backend.count(models.User) >= 1
    assert backend.count(models.User, family_name=user.family_name) == 1
    assert backend.count(models.User, family_name="nonexistent_xyz") == 0


def test_get_persisted_value(testclient, user, backend):
    """Test that get_persisted_value returns the stored value ignoring in-memory changes."""
    assert backend.get_persisted_value(user, "family_name") == user.family_name
    assert backend.get_persisted_value(user, "employee_number") == user.employee_number
    original_name = user.family_name
    user.family_name = "mutated"
    assert backend.get_persisted_value(user, "family_name") == original_name
    user.family_name = original_name


def test_get_persisted_value_after_save(testclient, user, foo_group, backend):
    """The stored value is returned for an attribute changed right after a save."""
    backend.save(foo_group)
    user.lock_date = datetime.datetime.now(datetime.UTC)
    assert backend.get_persisted_value(user, "lock_date") is None
    user.lock_date = None


def test_fuzzy_unique_attribute(user, moderator, admin, backend):
    """Test that fuzzy search works with single-valued attributes."""
    backend.reload(user)
    backend.reload(moderator)
    backend.reload(admin)

    assert set(backend.query(models.User)) == {user, moderator, admin}
    assert set(backend.fuzzy(models.User, "Jack")) == {moderator}
    assert set(backend.fuzzy(models.User, "Jack", ["formatted_name"])) == {moderator}
    assert set(backend.fuzzy(models.User, "Jack", ["user_name"])) == set()
    assert set(backend.fuzzy(models.User, "Jack", ["user_name", "formatted_name"])) == {
        moderator
    }
    assert set(backend.fuzzy(models.User, "moderator")) == {moderator}
    assert set(backend.fuzzy(models.User, "oderat")) == {moderator}
    assert set(backend.fuzzy(models.User, "oDeRat")) == {moderator}
    assert set(backend.fuzzy(models.User, "ack")) == {moderator}


def test_query_multiple_filters(user, moderator, backend):
    """Test that queries only return the instances that match all the filters."""
    matching = backend.query(models.User, user_name=user.user_name, emails=user.emails)
    assert list(matching) == [user]

    other = backend.query(
        models.User, user_name=user.user_name, emails=moderator.emails
    )
    assert not list(other)


def test_fuzzy_with_filters(user, moderator, admin, foo_group, backend):
    """Test that fuzzy search only returns the instances that match the filters."""
    backend.reload(user)
    backend.reload(moderator)
    backend.reload(admin)

    assert set(backend.fuzzy(models.User, "doe.test", ["emails"])) == {
        user,
        moderator,
        admin,
    }
    assert set(
        backend.fuzzy(models.User, "doe.test", ["emails"], groups=foo_group)
    ) == {user}


def test_fuzzy_multiple_attribute(user, moderator, admin, backend):
    """Test that fuzzy search works with multi-valued attributes."""
    backend.reload(user)
    backend.reload(moderator)
    backend.reload(admin)

    assert set(backend.query(models.User)) == {user, moderator, admin}
    assert set(backend.fuzzy(models.User, "jack@doe.test")) == {moderator}
    assert set(backend.fuzzy(models.User, "jack@doe.test", ["emails"])) == {moderator}
    assert set(backend.fuzzy(models.User, "jack@doe.test", ["formatted_name"])) == set()
    assert set(
        backend.fuzzy(models.User, "jack@doe.test", ["emails", "formatted_name"])
    ) == {moderator}
    assert set(backend.fuzzy(models.User, "ack@doe.te")) == {moderator}
    assert set(backend.fuzzy(models.User, "doe.test")) == {user, moderator, admin}


def test_model_references(testclient, user, foo_group, admin, bar_group, backend):
    """Test that relationships between models are correctly maintained."""
    assert foo_group.members == [user]
    assert user.groups == [foo_group]
    assert foo_group in backend.query(models.Group, members=user)
    assert user in backend.query(models.User, groups=foo_group)

    assert user not in bar_group.members
    assert bar_group not in user.groups
    user.groups = user.groups + [bar_group]
    backend.save(user)
    backend.reload(bar_group)

    assert user in bar_group.members
    assert bar_group in user.groups

    bar_group.members = [admin]
    backend.save(bar_group)
    backend.reload(user)

    assert user not in bar_group.members
    assert bar_group not in user.groups


def test_model_edition_datetime_is_precise(testclient, backend, user):
    """Two edits in the same second get different modification dates."""
    before = user.last_modified
    user.family_name = "bar"
    backend.save(user)
    assert user.last_modified > before


def test_model_creation_edition_datetime(testclient, backend):
    """Test that creation and modification timestamps are correctly tracked."""
    if "ldap" in backend.__class__.__module__:
        pytest.skip()

    with time_machine.travel("2020-01-01 02:00:00+00:00", tick=False):
        user = models.User(
            user_name="foo",
            family_name="foo",
            formatted_name="foo",
        )
        backend.save(user)
        assert user.created == datetime.datetime(2020, 1, 1, 2, tzinfo=datetime.UTC)
        assert user.last_modified == datetime.datetime(
            2020, 1, 1, 2, tzinfo=datetime.UTC
        )

    with time_machine.travel("2021-01-01 02:00:00+00:00", tick=False):
        user.family_name = "bar"
        backend.save(user)
        assert user.created == datetime.datetime(2020, 1, 1, 2, tzinfo=datetime.UTC)
        assert user.last_modified == datetime.datetime(
            2021, 1, 1, 2, tzinfo=datetime.UTC
        )

    backend.delete(user)


def test_attributes_are_computed_for_each_class():
    """A subclass computes its own attributes, even when its parent did it first."""
    from canaille.backends.models import Model

    class Parent(Model):
        foo: str | None = None

    class Child(Parent):
        bar: str | None = None

    assert "bar" not in Parent.attributes
    assert "bar" in Child.attributes


def test_backend_properties_are_attributes():
    """A backend can implement an attribute with a property."""
    from canaille.backends.models import BackendModel
    from canaille.backends.models import Model

    class Base(Model):
        foo: str | None = None

        @property
        def bar(self) -> str:
            return "bar"

    class Backend(Base, BackendModel):
        @property
        def foo(self):
            return "foo"

    assert "foo" in Backend.attributes
    assert "bar" not in Backend.attributes
    assert "foo" in Base.attributes

    instance = Backend()
    assert instance.foo == "foo"
    assert instance.bar == "bar"


def test_rename_user_and_group(testclient, backend, user, foo_group):
    """Changing a user name or a group name keeps the memberships."""
    user.user_name = "renamed"
    backend.save(user)

    renamed = backend.get(models.User, user_name="renamed")
    assert renamed is not None
    assert renamed.id == user.id
    assert backend.get(models.User, user_name="user") is None

    backend.reload(foo_group)
    assert renamed in foo_group.members

    foo_group.display_name = "renamed-group"
    backend.save(foo_group)

    renamed_group = backend.get(models.Group, display_name="renamed-group")
    assert renamed_group.id == foo_group.id
    assert backend.get(models.Group, display_name="foo") is None

    backend.reload(renamed)
    assert renamed_group in renamed.groups
