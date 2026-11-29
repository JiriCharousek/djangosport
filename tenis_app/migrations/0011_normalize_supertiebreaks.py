from django.db import migrations


def parse_score(value):
    if not value or value in ('0:0', '0-0', '0'):
        return 0, 0
    try:
        domestic, away = value.replace(' ', '').replace('-', ':').split(':')
        return int(domestic), int(away)
    except (ValueError, AttributeError):
        return 0, 0


def normalize_and_recalculate(apps, schema_editor):
    Zapas = apps.get_model('tenis_app', 'Zapas')
    valid_scores = {
        value for value, _label in Zapas._meta.get_field('set1').choices
    }

    for match in Zapas.objects.all().iterator():
        third_score = (match.set3 or '').strip()
        third_domestic, third_away = parse_score(third_score)
        is_legacy_supertiebreak = (
            (third_domestic or third_away)
            and third_score not in valid_scores
        )

        if is_legacy_supertiebreak and not match.tiebreak_set3:
            match.tiebreak_set3 = third_score
            match.set3 = '0:0'

        sets_domestic = 0
        sets_away = 0
        games_domestic = 0
        games_away = 0

        for score in (match.set1, match.set2):
            domestic, away = parse_score(score)
            games_domestic += domestic
            games_away += away
            if domestic > away:
                sets_domestic += 1
            elif away > domestic:
                sets_away += 1

        third_score = (match.set3 or '').strip()
        third_domestic, third_away = parse_score(third_score)
        if third_score in valid_scores and (third_domestic or third_away):
            games_domestic += third_domestic
            games_away += third_away
            if third_domestic > third_away:
                sets_domestic += 1
            elif third_away > third_domestic:
                sets_away += 1
        elif third_domestic or third_away:
            # A legacy supertiebreak still in set3 is authoritative if a
            # separate tiebreak value was already present; do not count games.
            if third_domestic > third_away:
                sets_domestic += 1
            elif third_away > third_domestic:
                sets_away += 1
        else:
            tie_domestic, tie_away = parse_score(match.tiebreak_set3)
            if tie_domestic > tie_away:
                sets_domestic += 1
            elif tie_away > tie_domestic:
                sets_away += 1

        match.sety_domaci = sets_domestic
        match.sety_hoste = sets_away
        match.gamy_domaci = games_domestic
        match.gamy_hoste = games_away
        match.odehrano = bool(sets_domestic or sets_away)
        match.save(update_fields=[
            'set1', 'set2', 'set3', 'tiebreak_set3',
            'sety_domaci', 'sety_hoste', 'gamy_domaci', 'gamy_hoste',
            'odehrano',
        ])


class Migration(migrations.Migration):

    dependencies = [
        ('tenis_app', '0010_hrac_rocnik'),
    ]

    operations = [
        migrations.RunPython(normalize_and_recalculate, migrations.RunPython.noop),
    ]
