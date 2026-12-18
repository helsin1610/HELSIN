"""A deliberately small JSON-Schema subset used to validate tool arguments.

Supported keywords: type (string/integer/boolean/array), enum, minLength/maxLength, pattern, minimum/maximum,
items, minItems/maxItems, required, properties, additionalProperties (always enforced as ``False``).
Unknown arguments are *rejected*, which is what stops a model (or an attacker steering one) from smuggling in
parameters such as ``user_id``.
"""
import re


class ArgumentError(ValueError):
    pass


def validate_arguments(schema, arguments):
    if not isinstance(arguments, dict):
        raise ArgumentError('arguments must be an object')
    properties = schema.get('properties', {})
    extra = set(arguments) - set(properties)
    if extra:
        raise ArgumentError(f'unexpected argument(s): {", ".join(sorted(extra))}')
    for name in schema.get('required', []):
        if name not in arguments:
            raise ArgumentError(f'missing required argument: {name}')
    cleaned = {}
    for name, value in arguments.items():
        cleaned[name] = _validate_value(properties[name], value, name)
    return cleaned


def _validate_value(spec, value, name):
    kind = spec.get('type')
    if kind == 'string':
        if not isinstance(value, str):
            raise ArgumentError(f'{name} must be a string')
        if len(value) > spec.get('maxLength', 200):
            raise ArgumentError(f'{name} is too long')
        if len(value) < spec.get('minLength', 0):
            raise ArgumentError(f'{name} is too short')
        if 'enum' in spec and value not in spec['enum']:
            raise ArgumentError(f'{name} must be one of {spec["enum"]}')
        if 'pattern' in spec and not re.fullmatch(spec['pattern'], value):
            raise ArgumentError(f'{name} has an invalid format')
        return value
    if kind == 'integer':
        if isinstance(value, bool) or not isinstance(value, int):
            raise ArgumentError(f'{name} must be an integer')
        if value < spec.get('minimum', -2**31) or value > spec.get('maximum', 2**31):
            raise ArgumentError(f'{name} is out of range')
        return value
    if kind == 'boolean':
        if not isinstance(value, bool):
            raise ArgumentError(f'{name} must be a boolean')
        return value
    if kind == 'array':
        if not isinstance(value, list):
            raise ArgumentError(f'{name} must be an array')
        if len(value) > spec.get('maxItems', 20) or len(value) < spec.get('minItems', 0):
            raise ArgumentError(f'{name} has an invalid number of items')
        return [_validate_value(spec['items'], item, f'{name}[]') for item in value]
    raise ArgumentError(f'{name}: unsupported schema type')
