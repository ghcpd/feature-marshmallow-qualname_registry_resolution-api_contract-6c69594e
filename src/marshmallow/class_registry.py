"""A registry of :class:`Schema <marshmallow.Schema>` classes. This allows for string
lookup of schemas, which may be used with
class:`fields.Nested <marshmallow.fields.Nested>`.

.. warning::

    This module is treated as private API.
    Users should not need to use this module directly.
"""
# ruff: noqa: ERA001

from __future__ import annotations

import typing

from marshmallow.exceptions import RegistryError

if typing.TYPE_CHECKING:
    from marshmallow import Schema

    SchemaType = type[Schema]

# {
#   <class_name>: <list of class objects>
#   <module_path_to_class>: <list of class objects>
# }
_registry = {}  # type: dict[str, list[SchemaType]]


def register(classname: str, cls: SchemaType) -> None:
    """Add a class to the registry of serializer classes. When a class is
    registered, an entry for both its classname and its full, module-qualified
    path are added to the registry.

    Example: ::

        class MyClass:
            pass


        register("MyClass", MyClass)
        # Registry:
        # {
        #   'MyClass': [path.to.MyClass],
        #   'path.to.MyClass': [path.to.MyClass],
        # }

    """
    # Module where the class is located
    module = cls.__module__
    # Full module path to the class using qualified name for better
    # disambiguation of classes defined in nested scopes
    qualname = getattr(cls, "__qualname__", classname)
    fullpath = f"{module}.{qualname}"
    # If the class is already registered; need to check if the entries are
    # in the same module as cls to avoid having multiple instances of the same
    # class in the registry
    if classname in _registry and not any(
        each.__module__ == module for each in _registry[classname]
    ):
        _registry[classname].append(cls)
    elif classname not in _registry:
        _registry[classname] = [cls]

    # Also register the full path
    if fullpath not in _registry:
        _registry.setdefault(fullpath, []).append(cls)
    else:
        # If fullpath does exist, replace existing entry
        _registry[fullpath] = [cls]

    # Also register the simple module.classname path for classes defined in
    # nested scopes (where __qualname__ differs from __name__, e.g. local classes
    # inside functions). This ensures "myapp.schemas.AddressSchema" resolves even
    # when the class was defined inside a function.
    simple_fullpath = f"{module}.{classname}"
    if simple_fullpath != fullpath:
        if simple_fullpath not in _registry:
            _registry.setdefault(simple_fullpath, []).append(cls)
        else:
            _registry[simple_fullpath] = [cls]


def unregister(classname: str) -> None:
    """Remove a class from the registry by its classname or full module-qualified path.

    Removes both the short classname entry and any corresponding fullpath entries
    when removing by short name. When removing by fullpath, also cleans up the
    short name entry if no other classes remain under that name.

    :param classname: The classname or full module-qualified path to remove.
    :raises: `marshmallow.exceptions.RegistryError` if the class cannot be found.

    .. versionadded:: 4.4.0
    """
    if classname not in _registry:
        raise RegistryError(
            f"Class with name {classname!r} was not found in the registry "
            "and cannot be unregistered."
        )

    classes = _registry.pop(classname)

    # If classname is a fullpath (contains dot), also clean up the short name entry
    if "." in classname:
        short_name = classname.rsplit(".", 1)[1]
        if short_name in _registry:
            _registry[short_name] = [
                cls for cls in _registry[short_name]
                if f"{cls.__module__}.{getattr(cls, '__qualname__', short_name)}" != classname
            ]
            if not _registry[short_name]:
                del _registry[short_name]
    else:
        # Removing by short name: also remove all corresponding fullpath entries
        for cls in classes:
            qualname = getattr(cls, "__qualname__", classname)
            fullpath = f"{cls.__module__}.{qualname}"
            _registry.pop(fullpath, None)


def is_registered(classname: str) -> bool:
    """Check whether a class is registered under the given name.

    :param classname: The classname or full module-qualified path to check.
    :returns: ``True`` if the class is registered, ``False`` otherwise.

    .. versionadded:: 4.4.0
    """
    return classname in _registry


def list_registered(*, fullpaths: bool = False) -> list[str]:
    """Return a sorted list of all registered class names.

    :param fullpaths: If ``True``, include full module-qualified paths.
        If ``False`` (default), only include short class names.
    :returns: Sorted list of registered names.

    .. versionadded:: 4.4.0
    """
    if fullpaths:
        return sorted(_registry.keys())
    return sorted(name for name in _registry if "." not in name)


def _resolve_by_suffix(classname: str) -> list[SchemaType]:
    """Find classes whose registered fullpath ends with the given name.

    This enables partial-path lookups for disambiguation, e.g., looking up
    "schemas.UserSchema" when the full path is "myapp.schemas.UserSchema".
    """
    suffix = f".{classname}"
    candidates: list[SchemaType] = []
    seen: set[int] = set()
    for key, cls_list in _registry.items():
        if key.endswith(suffix):
            for cls in cls_list:
                cls_id = id(cls)
                if cls_id not in seen:
                    seen.add(cls_id)
                    candidates.append(cls)
    return candidates


@typing.overload
def get_class(classname: str, *, all: typing.Literal[False] = ...) -> SchemaType: ...


@typing.overload
def get_class(
    classname: str, *, all: typing.Literal[True] = ...
) -> list[SchemaType]: ...


def get_class(classname: str, *, all: bool = False) -> list[SchemaType] | SchemaType:  # noqa: A002
    """Retrieve a class from the registry.

    Tries exact name match first, then falls back to suffix-based resolution
    for partial module-qualified paths.

    :raises: `marshmallow.exceptions.RegistryError` if the class cannot be found
        or if there are multiple entries for the given class name.
    """
    # Try exact match first
    classes = _registry.get(classname)

    # Fallback to suffix-based resolution for partial paths
    if classes is None:
        classes = _resolve_by_suffix(classname)
        if not classes:
            raise RegistryError(
                f"Class with name {classname!r} was not found. You may need "
                "to import the class."
            )
    if len(classes) > 1:
        if all:
            return classes
        raise RegistryError(
            f"Multiple classes with name {classname!r} "
            "were found. Please use the full, "
            "module-qualified path."
        )
    return classes[0]
