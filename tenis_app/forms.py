from django import forms
from .models import Zapas, Hrac

        

class HracForm(forms.ModelForm):
    class Meta:
        model = Hrac
        exclude = ['user', 'druhy_user','souteze' ]
        widgets = {
            'jmeno': forms.TextInput(attrs={'class': 'form-control', 'readonly': 'readonly'}),  # <-- 'readonly' zajistí, že pole nelze měnit
            'datum_narozeni': forms.DateInput(attrs={'type': 'date'}),
            'souteze': forms.RadioSelect(),
            'info': forms.Textarea(attrs={'rows': 4}),
        }



# forms.py

class ZapasForm(forms.ModelForm):
    class Meta:
        model = Zapas
        fields = [
            'datum', 'cas_odehrani',
            'hrac_domaci', 
            'hrac_hoste', 
            'set1', 'tiebreak_set1', 
            'set2', 'tiebreak_set2', 
            'set3', 'tiebreak_set3', 
            'poznamka', 
            'mice_bere_domaci'
        ]
        widgets = {
            'datum': forms.DateInput(attrs={'type': 'date'}),
            'cas_odehrani': forms.TimeInput(format='%H:%M', attrs={'type': 'time'}),
            'poznamka': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Zde můžete zapsat poznámku k zápasu...'}),
        }

    def __init__(self, *args, **kwargs):
        # 1. Vytáhneme si uživatele z parametrů (předáme ho z view)
        user = kwargs.pop('user', None) 
        super().__init__(*args, **kwargs)
        for field in ('datum', 'cas_odehrani'):
            self.fields[field].required = True
            self.fields[field].error_messages['required'] = "Doplňte datum a čas zápasu."

        # Třetí běžný set se vybírá stejně jako první dva.
        self.fields['set3'] = forms.ChoiceField(
            choices=Zapas.VYSLEDKY_SETU,
            widget=forms.Select(attrs={
                'style': 'width: 100%; text-align: center;',
                'class': 'form-control'
            }),
            initial='0:0',
            required=False
        )
        self.fields['tiebreak_set3'].widget.attrs.update({
            'placeholder': 'např. 10:6 nebo 7:5',
            'style': 'width: 100%; text-align: center;',
            'class': 'form-control'
        })

        # Starší supertiebreaky byly ručně zadané do set3. Při editaci
        # nabídneme jejich převod do správného pole.
        instance = kwargs.get('instance')
        if instance and instance.pk:
            legacy_score = (instance.set3 or '').strip()
            allowed_scores = {score for score, _label in Zapas.VYSLEDKY_SETU}
            if legacy_score not in allowed_scores and legacy_score not in ('', '0:0'):
                if not instance.tiebreak_set3:
                    self.initial['set3'] = '0:0'
                    self.initial['tiebreak_set3'] = legacy_score
                else:
                    self.fields['set3'].choices = list(self.fields['set3'].choices) + [
                        (legacy_score, legacy_score)
                    ]

        # 2. LOGIKA OPRÁVNĚNÍ:
        # Pokud uživatel není superuser, pole zakážeme (bude jen pro čtení) nebo schováme
        if user and not user.is_superuser:
            # Možnost A: Pole je vidět, ale nejde změnit (disabled)
            self.fields['mice_bere_domaci'].disabled = True
            self.fields['mice_bere_domaci'].help_text = "Pouze správce může měnit držitele míčů."
            
            # Možnost B: Pole úplně schovat
            # self.fields['mice_bere_domaci'].widget = forms.HiddenInput()