from django import forms


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(choices=[(i, str(i)) for i in range(1, 6)], coerce=int,
                                    error_messages={'required': 'امتیاز را انتخاب کنید.', 'invalid_choice': 'امتیاز معتبر نیست.'})
    title = forms.CharField(max_length=100, required=False, strip=True)
    body = forms.CharField(min_length=10, max_length=1500, strip=True,
                           error_messages={'required': 'متن نظر را بنویسید.', 'min_length': 'متن نظر باید حداقل ۱۰ نویسه باشد.',
                                           'max_length': 'متن نظر حداکثر ۱۵۰۰ نویسه می‌تواند باشد.'})
