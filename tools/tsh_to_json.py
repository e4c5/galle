'''
Reading tournaments from the files of TSH (http://www.poslarchive.com/tsh/)

config.tsh has the name, date, spread caps and pairing commands, the division
file (usually a.t) has one line per player:

    Name  rating  opponent numbers; scores; keyword values; keyword values ...

The opponent numbers refer to the position of the players in the file,
starting from one; opponent 0 is a bye, in which case the "score" is the
spread awarded for the bye.
'''
import datetime
import re
import time

from django.db import transaction

from pair.models import Tournament, Participant, RoundResult, TournamentRound

PLAYER_RE = re.compile(r'^(?P<name>.+?)\s+(?P<rating>\d{1,4})(?P<opponents>(?:\s+\d+)*)\s*$')

PAIRING_SYSTEMS = {
    'ns': TournamentRound.SWISS,
    'newswiss': TournamentRound.SWISS,
    'swiss': TournamentRound.SWISS,
    'koth': TournamentRound.KOTH,
    'rr': TournamentRound.ROUND_ROBIN,
    'roundrobin': TournamentRound.ROUND_ROBIN,
    'rand': TournamentRound.RANDOM,
    'random': TournamentRound.RANDOM,
}


class TSHImportError(ValueError):
    ''' The files cannot be imported. The message is fit for users '''


def tsh_to_json(path):
    '''
    Generated a JSON from a tournament data file
    '''
    with open(path) as f:
        return tsh_to_json_data(f)


def tsh_to_json_data(f):
    '''
    Parses the lines of a division file. Returns a list of dictionaries, one
    for each player. The first one is always the bye, so that the opponent
    numbers can be used as indexes into the list.
    '''
    players = [{'name': 'bye'}]

    for line_no, line in enumerate(f, start=1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        data = line.split(';')
        match = PLAYER_RE.match(data[0].strip())
        if not match:
            # opponents are numbered by their place in the file, so a line
            # that is left out would silently shift everybody after it
            raise TSHImportError('Line {0} of the data file is not a player: "{1}"'.format(
                line_no, line[:60]))

        name = match.group('name').strip()
        rating = match.group('rating')
        opponents = match.group('opponents').split()
        # a player who has been entered but not saved by TSH yet has no semicolons
        scores = data[1].split() if len(data) > 1 else []
        newr = None
        p12 = None
        rank = None
        offed = False

        for d in data[2:]:
            obj = d.split()
            if not obj:
                continue
            obj_name = obj[0]
            itms = obj[1:]

            if obj_name == 'p12':
                p12 = itms
            elif obj_name == 'newr':
                newr = itms
            elif obj_name == 'rrank':
                # after correcting for spread caps, this data may not be present
                # for all rounds if the rat or rrat commands have been executed.
                if not rank or len(itms) > len(rank):
                    rank = itms
            elif obj_name == 'rcrank' and rank is None:
                # rcank is without correcting for spread caps etc.
                rank = ['0'] + itms
            elif obj_name == 'off':
                offed = True

        if rank is not None and opponents and len(rank) > len(opponents):
            rank = rank[1:]

        players.append({'name': name, 'opponents': opponents, 'scores': scores,
            'p12': p12, 'rank': rank, 'newr': newr, 'off': offed, 'seed': len(players),
            'old_rating': rating})

    return players


def json_to_tsh(data):
    '''
    Reverse of tsh_to_json
    '''
    output = []
    for record in data:
        if record['name'] != 'bye':
            row = "{0} {1} {2}; {3}; ".format(record['name'],
                                              record['old_rating'],
                                              " ".join(record['opponents']),
                                              " ".join(record['scores']))
            board = record.get('board')
            if board:
                row += "board " + " ".join(board) + "; "

            p12 = record.get('p12')
            if p12:
                row += "p12 " + " ".join(p12) + ";"

            output.append(row)

    return output


def _unquote(value):
    return re.sub(r'''['"]''', '', value.split('#')[0]).strip()


def parse_date(value):
    '''
    Turns the free form dates of TSH, "May 25, 2019" or "May 25-26, 2019",
    into 2019-05-25. What cannot be understood is returned as it is.
    '''
    cleaned = re.sub(r' ?(and|&|-) ?[0-9]{1,2},', '', value)
    cleaned = re.sub(',', '', cleaned).strip()
    candidates = [cleaned]
    q = cleaned.split()
    if len(q) >= 3:
        candidates.append("{0} {1} {2}".format(q[0], q[1], q[-1]))

    for candidate in candidates:
        for fmt in ('%B %d %Y', '%b %d %Y', '%Y-%m-%d', '%d %B %Y', '%d %b %Y'):
            try:
                return time.strftime('%Y-%m-%d', time.strptime(candidate, fmt))
            except ValueError:
                pass
    return value


def _to_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_config(data):
    '''
    Picks what we need out of a config.tsh. Returns a dictionary with name,
    start_date, spread_caps (round number -> cap), default_cap (the cap for
    rounds that are not in spread_caps) and rounds, a list of dictionaries
    made from the autopair commands.
    '''
    config = {'name': '', 'start_date': None, 'spread_caps': {}, 'default_cap': None, 'rounds': []}
    seen = set()

    for line in data.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        if line.startswith('config') and '=' in line:
            cname, value = line.split('=', 1)
            cname = ' '.join(cname.split())

            if cname == "config event_name":
                config['name'] = _unquote(value)

            elif cname == "config event_date":
                config['start_date'] = parse_date(_unquote(value))

            elif cname == 'config spread_cap':
                caps = [int(cap) for cap in re.findall(r'\d+', value.split('#')[0])]
                if '[' in value:
                    config['spread_caps'] = {i + 1: cap for i, cap in enumerate(caps)}
                elif caps:
                    config['default_cap'] = caps[0]

        elif line.startswith('autopair'):
            # example: autopair a 0 1 ns 0 0
            # division, when this round is complete, pair this round, how, repeats, based on round
            parts = line.split()
            round_no = _to_int(parts[3]) if len(parts) > 4 else None
            if round_no is None or round_no < 1 or round_no in seen:
                continue
            seen.add(round_no)
            config['rounds'].append({
                'round_no': round_no,
                'pairing_system': PAIRING_SYSTEMS.get(parts[4].lower(), TournamentRound.MANUAL),
                'repeats': max(_to_int(parts[5] if len(parts) > 5 else None, 0), 0),
                'based_on': _to_int(parts[6] if len(parts) > 6 else None),
            })

    return config


def spread_cap_for(config, round_no):
    if not config:
        return None
    return config['spread_caps'].get(round_no, config['default_cap'])


def process_config_tsh(data):
    '''
    Import a tsh confirguration

    Returns (tournament, created). When the tournament is already there it is
    left alone. The parsed configuration is left on the tournament as
    tsh_config for the benefit of import_tournament.
    '''
    config = parse_config(data)
    name = config['name']
    slug = Tournament.tournament_slug(name)
    if not slug:
        raise TSHImportError('The configuration does not have an event name')

    start_date = config['start_date'] or datetime.date.today().isoformat()
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', start_date):
            raise ValueError(start_date)
        datetime.date.fromisoformat(start_date)
    except ValueError:
        raise TSHImportError(
            'The event date "{0}" is not understood, write it like "May 25, 2019"'.format(start_date))

    with transaction.atomic():
        tourney, created = Tournament.objects.get_or_create(
            slug=slug, defaults={'start_date': start_date, 'rated': True, 'name': name})

        if created:
            for rnd in config['rounds']:
                TournamentRound.objects.create(
                    tournament=tourney, spread_cap=spread_cap_for(config, rnd['round_no']), **rnd)

    tourney.tsh_config = config
    return tourney, created


def _first(player, i):
    ''' Who started: 1 this player, 2 the opponent, 0 not known '''
    p12 = player.get('p12') or []
    if i < len(p12) and p12[i] in ('1', '2'):
        return int(p12[i])
    return 0


def _score(player, i):
    scores = player.get('scores') or []
    if i < len(scores):
        try:
            return int(scores[i])
        except ValueError:
            raise TSHImportError('{0} has a score that is not a number'.format(player['name']))
    return None


def _position(player, i):
    rank = player.get('rank')
    if rank and not player.get('off') and i < len(rank):
        return _to_int(rank[i])
    return None


@transaction.atomic
def import_tournament(players, tourney, config=None):
    '''
    Stores the players and results that tsh_to_json_data produced.

    Each results row gets the spread of that game, limited by the spread cap
    of the round. The totals of the participants are then worked out from
    the rows, exactly as they are when scores are entered by hand.
    '''
    if not players or len(players) < 2:
        raise TSHImportError('The data file does not contain any players')
    if config is None:
        config = getattr(tourney, 'tsh_config', None)

    for values in players[1:]:
        participant = Participant.get_by_player(values['name'], tourney)
        participant.old_rating = _to_int(values.get('old_rating'), 0)
        participant.seed = values.get('seed') or 0
        participant.offed = 1 if values.get('off') else 0

        newr = _to_int((values.get('newr') or [None])[-1])
        if newr and tourney.rated:
            participant.new_rating = max(newr, 500)
        participant.save()
        values['participant'] = participant

    rounds = {rnd.round_no: rnd for rnd in tourney.rounds.all()}

    def get_round(round_no):
        if round_no not in rounds:
            # only the rounds with autopair commands are in the configuration
            rounds[round_no] = TournamentRound.objects.create(
                tournament=tourney, round_no=round_no, pairing_system=TournamentRound.MANUAL,
                spread_cap=spread_cap_for(config, round_no))
        return rounds[round_no]

    bye_participant = None
    results = []
    for player in players[1:]:
        participant = player['participant']

        for i, opposite in enumerate(player['opponents']):
            number = _to_int(opposite, -1)
            if number < 0 or number >= len(players):
                raise TSHImportError('{0} has an opponent ({1}) who is not in the file'.format(
                    player['name'], opposite))

            rnd = get_round(i + 1)
            score = _score(player, i)
            row = {'participant': participant, 'tournament': tourney, 'game': rnd,
                   'position': _position(player, i)}

            if number == 0:
                # a bye, the score is the spread that was awarded (or deducted)
                if bye_participant is None:
                    bye_participant = tourney.get_bye_participant()
                if score is None:
                    score_for = score_against = None
                else:
                    score_for, score_against = max(score, 0), max(-score, 0)
                spread = RoundResult.capped_spread(score_for, score_against, rnd.spread_cap)
                results.append(RoundResult(
                    opponent=bye_participant, score_for=score_for, score_against=score_against,
                    spread=spread, first=0, **row))
                results.append(RoundResult(
                    participant=bye_participant, opponent=participant, tournament=tourney,
                    game=rnd, score_for=score_against, score_against=score_for,
                    spread=-spread, first=0))
                continue

            opponent = players[number]
            opponent_score = _score(opponent, i)
            if score is None or opponent_score is None:
                # paired, not played yet
                score = opponent_score = None

            results.append(RoundResult(
                opponent=opponent['participant'], score_for=score, score_against=opponent_score,
                spread=RoundResult.capped_spread(score, opponent_score, rnd.spread_cap),
                first=_first(player, i), **row))

    RoundResult.objects.bulk_create(results)
    tourney.recompute_standings()
    return tourney
