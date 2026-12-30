import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { ANON, ME, calls, renderApp, stubApi } from './test/helpers.jsx';

const TOURNAMENT = {
  id: 7,
  name: 'Galle Open',
  start_date: '2026-01-10',
  rated: true,
  slug: 'galle-open',
  num_rounds: 3,
  current_round: 1,
  rounds: [1, 2, 3].map((n) => ({
    id: n,
    round_no: n,
    spread_cap: n === 1 ? 200 : null,
    pairing_system: n === 3 ? 'KOTH' : 'SWISS',
    repeats: 0,
    based_on: n - 1,
  })),
};

const result = (id, pid, participant, oid, opponent, sf = null, sa = null) => ({
  id,
  round_no: 1,
  participant_id: pid,
  participant,
  opponent_id: oid,
  opponent,
  score_for: sf,
  score_against: sa,
  spread: sf == null ? 0 : sf - sa,
  first: 1,
});

const ROUND1 = [
  result(1, 10, 'Alice Smith', 11, 'Bob Jones'),
  result(2, 11, 'Bob Jones', 10, 'Alice Smith'),
  result(3, 13, 'Dan Brown', 12, 'Carol White'),
  result(4, 12, 'Carol White', 13, 'Dan Brown'),
  result(5, 14, 'Eve Black', 99, 'Bye', 100, 0),
];

const participant = (id, name, position, extra = {}) => ({
  id,
  player: { id: id + 100, full_name: name, country: 'SL', slug: name, wespa_rating: null, national_rating: 1500 },
  games: 3,
  wins: 2,
  spread: 120,
  old_rating: null,
  new_rating: null,
  position,
  offed: 0,
  seed: position,
  ...extra,
});

describe('tournament list', () => {
  it('renders the tournaments with links', async () => {
    stubApi({
      'GET /api/me/': ME,
      'GET /api/': [
        { id: 7, name: 'Galle Open', start_date: '2026-01-10', rated: true, slug: 'galle-open' },
        { id: 8, name: 'Kandy Cup', start_date: '2026-02-01', rated: false, slug: 'kandy-cup' },
      ],
    });
    renderApp('/');
    expect(await screen.findByRole('heading', { name: 'Tournaments' })).toBeInTheDocument();
    const link = await screen.findByRole('link', { name: 'Galle Open' });
    expect(link).toHaveAttribute('href', '/tournament/galle-open/');
    expect(screen.getByText('2026-02-01')).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'New Tournament' })).toHaveAttribute('href', '/new/');
    expect(screen.getByRole('link', { name: 'TSH Import' })).toHaveAttribute('href', '/import/');
    expect(screen.getByText('bob')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument();
  });

  it('hides write controls from anonymous users', async () => {
    stubApi({ 'GET /api/me/': ANON, 'GET /api/': [] });
    renderApp('/');
    const login = await screen.findByRole('link', { name: 'Log in' });
    expect(login).toHaveAttribute('href', '/accounts/login/?next=%2F');
    expect(screen.queryByRole('link', { name: 'New Tournament' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'TSH Import' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Log out' })).not.toBeInTheDocument();
  });
});

describe('scoring', () => {
  const routes = (me, extra = {}) => ({
    'GET /api/me/': me,
    'GET /api/galle-open/': TOURNAMENT,
    'GET /api/7/results/?round=1': ROUND1,
    ...extra,
  });

  it('shows one row per game and the counter', async () => {
    stubApi(routes(ME));
    renderApp('/tournament/galle-open/scoring');
    expect(await screen.findByText('0 of 2 games entered')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Galle Open' })).toBeInTheDocument();
    expect(screen.getAllByTestId('score-row')).toHaveLength(2);
    expect(screen.getAllByRole('button', { name: 'Save' })).toHaveLength(2);
  });

  it('saving a row PATCHes the row with the lower participant id', async () => {
    const user = userEvent.setup();
    const fetch = stubApi(
      routes(ME, { 'PATCH /api/7/results/4/': (body) => [200, { ...ROUND1[3], ...body }] }),
    );
    renderApp('/tournament/galle-open/scoring');
    // Carol (12) v Dan (13) is shown from Carol's side: row id 4.
    await user.type(await screen.findByLabelText('Carol White score'), '410');
    await user.type(screen.getByLabelText('Dan Brown score'), '380');
    const row = screen.getByLabelText('Carol White score').closest('tr');
    await user.click(within(row).getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(calls(fetch, 'PATCH')).toHaveLength(1));
    expect(calls(fetch, 'PATCH')[0]).toEqual([
      '/api/7/results/4/',
      { score_for: 410, score_against: 380 },
    ]);
    // ... and then refetches the round rather than patching state by hand.
    await waitFor(() =>
      expect(calls(fetch, 'GET').filter(([url]) => url === '/api/7/results/?round=1')).toHaveLength(2),
    );
  });

  it('Enter in a score input saves the row', async () => {
    const user = userEvent.setup();
    const fetch = stubApi(routes(ME, { 'PATCH /api/7/results/1/': (body) => [200, body] }));
    renderApp('/tournament/galle-open/scoring');
    await user.type(await screen.findByLabelText('Alice Smith score'), '300');
    await user.type(screen.getByLabelText('Bob Jones score'), '299{Enter}');
    await waitFor(() =>
      expect(calls(fetch, 'PATCH')).toEqual([
        ['/api/7/results/1/', { score_for: 300, score_against: 299 }],
      ]),
    );
  });

  it("quick entry by the opponent's name swaps the scores", async () => {
    const user = userEvent.setup();
    const fetch = stubApi(routes(ME, { 'PATCH /api/7/results/1/': (body) => [200, body] }));
    renderApp('/tournament/galle-open/scoring');
    const quick = await screen.findByLabelText('Quick entry');
    expect(quick).toHaveAttribute('placeholder', 'name score-for score-against');
    await user.type(quick, 'bob 420 390{Enter}');
    await waitFor(() =>
      expect(calls(fetch, 'PATCH')).toEqual([
        ['/api/7/results/1/', { score_for: 390, score_against: 420 }],
      ]),
    );
    await waitFor(() => expect(quick).toHaveValue(''));
  });

  it('quick entry reports no and multiple matches without calling the API', async () => {
    const user = userEvent.setup();
    const fetch = stubApi(routes(ME));
    renderApp('/tournament/galle-open/scoring');
    const quick = await screen.findByLabelText('Quick entry');
    await user.type(quick, 'zzz 1 2{Enter}');
    expect(await screen.findByText('No matches')).toBeInTheDocument();
    await user.clear(quick);
    await user.type(quick, 'o 1 2{Enter}');
    expect(await screen.findByText('Multiple matches')).toBeInTheDocument();
    expect(calls(fetch, 'PATCH')).toHaveLength(0);
  });

  it('shows the server error when a save is rejected', async () => {
    const user = userEvent.setup();
    stubApi(
      routes(ME, { 'PATCH /api/7/results/1/': () => [400, { score_for: ['Too high.'] }] }),
    );
    renderApp('/tournament/galle-open/scoring');
    await user.type(await screen.findByLabelText('Alice Smith score'), '9999');
    await user.type(screen.getByLabelText('Bob Jones score'), '1{Enter}');
    expect(await screen.findByText('score_for: Too high.')).toBeInTheDocument();
  });

  it('anonymous users see scores but no write controls', async () => {
    stubApi(routes(ANON));
    renderApp('/tournament/galle-open/scoring');
    expect(await screen.findByText('0 of 2 games entered')).toBeInTheDocument();
    expect(screen.getByText('Log in to make changes')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Quick entry')).not.toBeInTheDocument();
    expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument();
  });
});

describe('draw', () => {
  it('lists one line per game and surfaces the pairing error', async () => {
    const user = userEvent.setup();
    stubApi({
      'GET /api/me/': ME,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/results/?round=1': ROUND1,
      'POST /api/7/pair/': () => [400, { detail: 'Round 1 is not complete' }],
    });
    renderApp('/tournament/galle-open/draw');
    expect(await screen.findByRole('heading', { name: 'Round 1' })).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByTestId('draw-game')).toHaveLength(3));
    expect(screen.getByRole('button', { name: 'Undo pairing' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Pair next round' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Round 1 is not complete');
  });

  it('anonymous users cannot pair', async () => {
    stubApi({
      'GET /api/me/': ANON,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/results/?round=1': ROUND1,
    });
    renderApp('/tournament/galle-open/draw');
    await waitFor(() => expect(screen.getAllByTestId('draw-game')).toHaveLength(3));
    expect(screen.queryByRole('button', { name: 'Pair next round' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Undo pairing' })).not.toBeInTheDocument();
  });
});

describe('standings and player page', () => {
  const PARTICIPANTS = [
    participant(10, 'Alice Smith', 1),
    participant(11, 'Bob Jones', 2, { wins: 1, spread: -40, offed: 1 }),
  ];

  it('shows position, wins, losses and spread', async () => {
    stubApi({
      'GET /api/me/': ANON,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/participant/': PARTICIPANTS,
    });
    renderApp('/tournament/galle-open/');
    const link = await screen.findByRole('link', { name: 'Alice Smith' });
    expect(link).toHaveAttribute('href', '/tournament/galle-open/player/10');
    const cells = within(link.closest('tr')).getAllByRole('cell').map((c) => c.textContent);
    expect(cells).toEqual(['1', 'Alice Smith', '2', '1', '+120']);
    expect(screen.getByRole('link', { name: 'Bob Jones' }).closest('tr')).toHaveClass('withdrawn');
    for (const tab of ['Standings', 'Scoring', 'Draw', 'Rounds', 'Players', 'Settings']) {
      expect(screen.getByRole('link', { name: tab })).toBeInTheDocument();
    }
  });

  it('player page shows the summary and edits a result', async () => {
    const user = userEvent.setup();
    const fetch = stubApi({
      'GET /api/me/': ME,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/participant/': PARTICIPANTS,
      'GET /api/7/results/?participant=11': [result(2, 11, 'Bob Jones', 10, 'Alice Smith', 300, 340)],
      'PATCH /api/7/results/2/': (body) => [200, body],
    });
    renderApp('/tournament/galle-open/player/11');
    expect(await screen.findByRole('heading', { name: 'Bob Jones' })).toBeInTheDocument();
    expect(screen.getByText('In 2nd place with 1 wins and a margin of -40')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Alice Smith' })).toHaveAttribute(
      'href',
      '/tournament/galle-open/player/10',
    );
    await user.click(screen.getByRole('button', { name: 'Edit' }));
    const scoreFor = screen.getByLabelText('Score for');
    expect(scoreFor).toHaveValue(300);
    await user.clear(scoreFor);
    await user.type(scoreFor, '350{Enter}');
    await waitFor(() =>
      expect(calls(fetch, 'PATCH')).toEqual([
        ['/api/7/results/2/', { score_for: 350, score_against: 340 }],
      ]),
    );
  });
});

describe('players', () => {
  it('anonymous users see the list but no write controls', async () => {
    stubApi({
      'GET /api/me/': ANON,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/participant/': [participant(10, 'Alice Smith', 1)],
    });
    renderApp('/tournament/galle-open/players');
    expect(await screen.findByRole('link', { name: 'Alice Smith' })).toBeInTheDocument();
    expect(screen.getByText('Log in to make changes')).toBeInTheDocument();
    expect(screen.queryByLabelText('Add player')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Create player' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Withdraw' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();
  });

  it('shows why the server refused a player', async () => {
    const user = userEvent.setup();
    let reply = [400, { player_id: ['Player does not exist'] }];
    stubApi({
      'GET /api/me/': ME,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/participant/': [],
      'GET /api/player/search/?q=smi': [
        { id: 300, full_name: 'Zoe Smith', national_rating: null, wespa_rating: 1234 },
      ],
      'POST /api/7/participant/': () => reply,
    });
    renderApp('/tournament/galle-open/players');
    const box = await screen.findByLabelText('Add player');
    await user.type(box, 'smi');
    await user.click(await screen.findByRole('option', { name: /Zoe Smith/ }));
    expect(await screen.findByText(/Player does not exist/)).toBeInTheDocument();
    expect(screen.queryByText('Already added')).not.toBeInTheDocument();

    // somebody else registered her in the meantime
    reply = [400, { player_id: ['The player is already registered'] }];
    await user.click(await screen.findByRole('option', { name: /Zoe Smith/ }));
    expect(await screen.findByText('Already added')).toBeInTheDocument();

    // "already" alone does not make it a duplicate
    reply = [400, { detail: 'The tournament is already finished' }];
    await user.click(await screen.findByRole('option', { name: /Zoe Smith/ }));
    expect(await screen.findByText('The tournament is already finished')).toBeInTheDocument();
  });

  it('searches, adds a player and reports duplicates', async () => {
    const user = userEvent.setup();
    const list = [participant(10, 'Alice Smith', 1)];
    const fetch = stubApi({
      'GET /api/me/': ME,
      'GET /api/galle-open/': TOURNAMENT,
      'GET /api/7/participant/': () => [200, list],
      'GET /api/player/search/?q=smi': [
        { id: 110, full_name: 'Alice Smith', national_rating: 1500, wespa_rating: null },
        { id: 300, full_name: 'Zoe Smith', national_rating: null, wespa_rating: 1234 },
      ],
      'POST /api/7/participant/': (body) => {
        const created = participant(200, 'Zoe Smith', 2);
        created.player.id = body.player_id;
        list.push(created);
        return [201, created];
      },
      'DELETE /api/7/participant/10/': () => [400, { detail: 'Alice Smith has results' }],
    });
    renderApp('/tournament/galle-open/players');
    const box = await screen.findByLabelText('Add player');
    await user.type(box, 'smi');
    await user.click(await screen.findByRole('option', { name: /Zoe Smith/ }));
    await waitFor(() =>
      expect(calls(fetch, 'POST')).toEqual([['/api/7/participant/', { player_id: 300 }]]),
    );
    expect(await screen.findByRole('link', { name: 'Zoe Smith' })).toBeInTheDocument();
    expect(box).toHaveValue('');

    // Alice is already in: Enter picks the first match and reports the duplicate.
    await user.type(box, 'smi');
    const alice = await screen.findByRole('option', { name: /Alice Smith/ });
    expect(box).toHaveAttribute('aria-expanded', 'true');
    expect(box).toHaveAttribute('aria-activedescendant', alice.id);
    expect(alice).toHaveAttribute('aria-selected', 'true');
    await user.keyboard('{Enter}');
    expect(await screen.findByText('Already added')).toBeInTheDocument();
    expect(calls(fetch, 'POST')).toHaveLength(1);

    // A refused removal shows the server's reason.
    await user.click(screen.getAllByRole('button', { name: 'Remove' })[0]);
    expect(await screen.findByText('Alice Smith has results')).toBeInTheDocument();
  });
});

describe('tournament form', () => {
  it('resizes rounds keeping the first rows, and POSTs the contract payload', async () => {
    const user = userEvent.setup();
    const fetch = stubApi({
      'GET /api/me/': ME,
      'POST /api/': (body) => [201, { ...body, id: 9, slug: 'new-one' }],
      'GET /api/new-one/': { ...TOURNAMENT, id: 9, slug: 'new-one', name: 'New One', current_round: 0 },
      'GET /api/9/participant/': [],
    });
    renderApp('/new/');
    expect(await screen.findByRole('heading', { name: 'Create new tournament' })).toBeInTheDocument();
    await user.type(screen.getByLabelText('Tournament name'), 'New One');
    const date = screen.getByLabelText('Date');
    await user.clear(date);
    await user.type(date, '2026-03-04');
    const rounds = screen.getByLabelText('Number of rounds');
    await user.clear(rounds);
    await user.type(rounds, '3');
    await user.selectOptions(screen.getByLabelText('Round 1 pairing system'), 'Round Robin');
    await user.type(screen.getByLabelText('Round 1 spread cap'), '150');
    await user.selectOptions(screen.getByLabelText('Round 3 pairing system'), 'King of the Hill');
    await user.clear(rounds);
    await user.type(rounds, '2');
    expect(screen.queryByLabelText('Round 3 pairing system')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Round 1 pairing system')).toHaveValue('ROUND_ROBIN');
    // repeats only make sense for Swiss rounds
    expect(screen.getByLabelText('Round 1 repeats')).toBeDisabled();
    const repeats = screen.getByLabelText('Round 2 repeats');
    await user.clear(repeats);
    await user.type(repeats, '2');
    await user.click(screen.getByLabelText('Rated'));
    await user.click(screen.getByRole('button', { name: 'Create tournament' }));

    await waitFor(() => expect(calls(fetch, 'POST')).toHaveLength(1));
    expect(calls(fetch, 'POST')[0]).toEqual([
      '/api/',
      {
        name: 'New One',
        start_date: '2026-03-04',
        rated: true,
        rounds: [
          { round_no: 1, pairing_system: 'ROUND_ROBIN', spread_cap: 150, repeats: 0, based_on: 0 },
          { round_no: 2, pairing_system: 'SWISS', spread_cap: null, repeats: 2, based_on: 1 },
        ],
      },
    ]);
    // ... then lands on the new tournament's Players tab.
    expect(await screen.findByLabelText('Add player')).toBeInTheDocument();
  });

  it('settings form is prefilled and PUTs', async () => {
    const user = userEvent.setup();
    const fetch = stubApi({
      'GET /api/me/': ME,
      'GET /api/galle-open/': TOURNAMENT,
      'PUT /api/galle-open/': (body) => [200, { ...TOURNAMENT, ...body }],
    });
    renderApp('/tournament/galle-open/settings');
    expect(await screen.findByRole('heading', { name: 'Edit Settings' })).toBeInTheDocument();
    expect(screen.getByLabelText('Tournament name')).toHaveValue('Galle Open');
    expect(screen.getByLabelText('Date')).toHaveValue('2026-01-10');
    expect(screen.getByLabelText('Number of rounds')).toHaveValue(3);
    expect(screen.getByLabelText('Rated')).toBeChecked();
    expect(screen.getByLabelText('Round 1 spread cap')).toHaveValue(200);
    expect(screen.getByLabelText('Round 3 pairing system')).toHaveValue('KOTH');
    expect(screen.getByRole('button', { name: 'Delete tournament' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save settings' }));
    await waitFor(() => expect(calls(fetch, 'PUT')).toHaveLength(1));
    const [url, body] = calls(fetch, 'PUT')[0];
    expect(url).toBe('/api/galle-open/');
    expect(body.rounds).toHaveLength(3);
    expect(body.rounds[0]).toMatchObject({ id: 1, round_no: 1, spread_cap: 200 });
    expect(await screen.findByText('Settings saved')).toBeInTheDocument();
  });
});
