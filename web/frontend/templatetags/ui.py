from django import template

register = template.Library()

@register.simple_tag(takes_context=True)
def query_url(context, **kwargs):
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return "?" + query.urlencode()

@register.filter
def short_name(value):
    return "".join(part[0] for part in value.split()[-2:]).upper()

@register.filter
def get_item(mapping, key):
    return mapping.get(key, "")
