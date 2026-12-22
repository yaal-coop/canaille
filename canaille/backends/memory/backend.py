import copy
import datetime
import uuid
from typing import Any

from flask import current_app

from canaille.app.configuration import CheckResult
from canaille.app.models import MODELS
from canaille.backends import Backend
from canaille.backends import get_lockout_delay_message


def listify(value) -> list:
    if value is None:
        return []

    return value if isinstance(value, list) else [value]


class MemoryBackend(Backend):
    indexes: dict[str, dict[str, Any]] | None = None
    """Associates ids and states."""

    attribute_indexes = None
    """Associates attribute values and ids."""

    def index(self, model):
        if not self.indexes:
            self.indexes = {}

        model_name = model if isinstance(model, str) else model.__name__
        return self.indexes.setdefault(model_name, {})

    def attribute_index(self, model, attribute="id"):
        if not self.attribute_indexes:
            self.attribute_indexes = {}

        model_name = model if isinstance(model, str) else model.__name__
        return self.attribute_indexes.setdefault(model_name, {}).setdefault(
            attribute, {}
        )

    @classmethod
    def install(cls, app) -> None:
        pass

    def setup(self) -> None:
        pass

    def teardown(self) -> None:
        pass

    @classmethod
    def check_network_config(cls, config):
        return CheckResult(message="Memory backend don't need configuration")

    def has_account_lockability(self) -> bool:
        return True

    def has_otp_support(self) -> bool:
        return True

    def check_user_password(self, user, password):
        if current_app.features.has_intruder_lockout:
            if current_lockout_delay := user.get_intruder_lockout_delay():
                self.save(user)
                return (False, get_lockout_delay_message(current_lockout_delay))

        if password != user.password:
            if (
                current_app.features.has_intruder_lockout
                or current_app.features.has_captcha
            ):
                self.record_failed_attempt(user)
            return (False, None)

        if user.locked:
            return (False, "Your account has been locked.")

        if (
            current_app.features.has_intruder_lockout
            or current_app.features.has_captcha
        ):
            user.password_failure_timestamps = []
            self.save(user)
        return (True, None)

    def set_user_password(self, user, password) -> None:
        user.password = password
        user.password_last_update = datetime.datetime.now(datetime.UTC).replace(
            microsecond=0
        )

        self.save(user)

    def get_persisted_value(self, instance, attribute):
        if not instance.id:
            return []
        stored = self.get(type(instance), instance.id)
        return getattr(stored, attribute, []) if stored else []

    def do_query(self, model, *args, **kwargs):
        # if there is no filter, return all models
        if not kwargs:
            states = self.index(model).values()
            return [model(**state) for state in states]

        # get the ids that match all the attributes from the attribute indexes
        ids = set.intersection(
            *(
                {
                    id
                    for value in model.serialize(listify(values))
                    for id in self.attribute_index(model, attribute).get(value, [])
                }
                for attribute, values in kwargs.items()
            )
        )

        # get the states from the ids
        states = [self.index(model)[id] for id in ids]

        # initialize instances from the states
        instances = [model(**state) for state in states]
        for instance in instances:
            # TODO: maybe find a way to not initialize the cache in the first place?
            instance._cache = {}

        return instances

    def do_count(self, model, *args, **kwargs):
        if not kwargs:
            return len(self.index(model))
        return len(self.do_query(model, *args, **kwargs))

    def fuzzy(self, model, query, attributes=None, **kwargs):
        attributes = attributes or model.attributes
        instances = self.query(model, **kwargs)

        return [
            instance
            for instance in instances
            if any(
                query.lower() in value.lower()
                for attribute in attributes
                for value in listify(instance._state.get(attribute, []))
                if isinstance(value, str)
            )
        ]

    def get(self, model, identifier=None, /, **kwargs):
        if identifier:
            return (
                self.get(model, **{model.identifier_attribute: identifier})
                or self.get(model, id=identifier)
                or None
            )

        results = self.query(model, **kwargs)
        return results[0] if results else None

    def do_restore(self, models):
        for model_name, model in MODELS.items():
            for state in models.get(model_name, []):
                Backend.instance.save(model(**state))

    def do_save(self, instance) -> None:
        if not instance.id:
            instance.id = str(uuid.uuid4())

        instance.last_modified = datetime.datetime.now(datetime.UTC)
        if not instance.created:
            instance.created = instance.last_modified

        self.index_delete(instance)
        self.index_save(instance)
        instance._cache = {}

    def do_delete(self, instance) -> None:
        self.index_delete(instance)
        self.delete_references(instance)

    def do_reload(self, instance) -> None:
        instance._state = Backend.instance.get(
            instance.__class__, id=instance.id
        )._state
        instance._cache = {}

    def index_save(self, instance) -> None:
        # update the id index
        self.index(instance.__class__)[instance.id] = copy.deepcopy(instance._state)

        # update the index for each attribute
        for attribute in instance.attributes:
            attribute_values = listify(instance._state.get(attribute, []))
            for value in attribute_values:
                self.attribute_index(instance.__class__, attribute).setdefault(
                    value, set()
                ).add(instance.id)

        # update the mirror attributes of the submodel instances
        for attribute in instance.attributes:
            model, mirror_attribute = instance.get_model_annotations(attribute)
            if not model or not self.index(model) or not mirror_attribute:
                continue

            mirror_attribute_index = self.attribute_index(
                model, mirror_attribute
            ).setdefault(instance.id, set())
            for subinstance_id in listify(instance._state.get(attribute, [])):
                # add the current object in the subinstance state
                subinstance_state = self.index(model)[subinstance_id]
                subinstance_state.setdefault(mirror_attribute, [])
                if instance.id not in subinstance_state[mirror_attribute]:
                    subinstance_state[mirror_attribute].append(instance.id)

                # add the current object in the subinstance index
                mirror_attribute_index.add(subinstance_id)

    def index_delete(self, instance) -> None:
        if instance.id not in self.index(instance.__class__):
            return

        old_state = self.index(instance.__class__)[instance.id]

        # update the index for each attribute
        for attribute in instance.attributes:
            attribute_values = listify(old_state.get(attribute, []))
            for value in attribute_values:
                attr_index = self.attribute_index(instance.__class__, attribute)
                if value in attr_index and instance.id in attr_index[value]:
                    attr_index[value].remove(instance.id)

            # update the mirror attributes of the submodel instances
            model, mirror_attribute = instance.get_model_annotations(attribute)
            if not model or not self.index(model) or not mirror_attribute:
                continue

            mirror_attribute_index = self.attribute_index(
                model, mirror_attribute
            ).setdefault(instance.id, set())
            for subinstance_id in listify(
                self.index(instance.__class__)[instance.id].get(attribute, [])
            ):
                # remove the current object from the subinstance state
                subinstance_state = self.index(model)[subinstance_id]
                subinstance_state[mirror_attribute].remove(instance.id)

                # remove the current object from the subinstance index
                mirror_attribute_index.remove(subinstance_id)

        # update the id index
        del self.index(instance.__class__)[instance.id]

    def delete_references(self, instance) -> None:
        """Remove a deleted instance from the attributes with a backref that point to it."""
        for model in MODELS.values():
            for attribute in model.attributes:
                target, mirror_attribute = model.get_model_annotations(attribute)
                if (
                    not mirror_attribute
                    or target.__name__ != instance.__class__.__name__
                ):
                    continue

                attribute_index = self.attribute_index(model, attribute)
                for subinstance_id in attribute_index.pop(instance.id, set()):
                    subinstance_state = self.index(model)[subinstance_id]
                    value = subinstance_state.get(attribute)
                    subinstance_state[attribute] = (
                        [item for item in value if item != instance.id]
                        if isinstance(value, list)
                        else None
                    )

    def record_failed_attempt(self, user) -> None:
        timestamps = user.password_failure_timestamps or []
        timestamps.append(datetime.datetime.now(datetime.UTC))
        user.password_failure_timestamps = timestamps
        self.save(user)
