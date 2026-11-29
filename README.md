# Twofold

A private daily question for two partners, running entirely inside Home Assistant.

Each day Twofold asks you both the same question. You each answer on your own phone or dashboard. Neither of you can see the other's answer until you have both answered, and then both unlock together.

Nothing leaves your Home Assistant. There is no account, no cloud service and no outside API.

## What it does

- **One question a day**, from a built-in library of 215 questions in nine categories. You choose which categories are in play. Parenting starts switched off.
- **Answer, then reveal.** Your answer stays hidden from your partner until theirs is in. Until then you can change it; after the reveal both are locked.
- **Add your own questions.** Either partner can add a question. It waits a random number of days (3 to 21 by default) and then turns up like any other. Twofold does not record who wrote it, shows no list of waiting questions, and does not tell anyone that one was added.
- **Phone notifications**, each with its own switch: the new question, "your partner has answered", "you have both answered", and an evening reminder. You can answer straight from the notification.
- **A streak** of days you have both answered, and a running total.
- **Swap** today's question once, before either of you answers.
- **A dashboard card** (`custom:twofold-card`) with today's question, earlier questions and the add-your-own form.
- **A sensor** (`sensor.twofold_today`) with today's progress and the streak. It never carries the question or the answers, so it is safe on a shared dashboard.

## Setup

1. Each partner needs their own Home Assistant login, linked to a person. That login is what keeps answers private.
2. Add the integration: **Settings → Devices & services → Add integration → Twofold**, and choose the two partners.
3. Add the card to a dashboard: **Add card → Twofold**.
4. Optional: **Configure** on the integration to choose categories, times and notifications.

Twofold finds each partner's phone from their person's device tracker. If it picks the wrong one, choose the phone under **Configure → Partners and phones**.

## Settings

| Section | Setting | Default |
| --- | --- | --- |
| Questions | Time the daily question arrives | 7:00 AM |
| Questions | Categories to ask from | All except Parenting |
| Questions | Allow swapping today's question once | On |
| Questions | Let partners add their own questions | On |
| Questions | Shortest and longest wait for an added question | 3 and 21 days |
| Notifications | New question | On |
| Notifications | Show the question text in the notification | On |
| Notifications | Answer from the notification | On |
| Notifications | Partner has answered | On |
| Notifications | Both answers are in | On |
| Notifications | Evening reminder, and its time | On, 8:00 PM |
| Notifications | Page to open when a notification is tapped | Empty |

## Privacy, and its limits

- The card and its API work out who is asking from the signed-in Home Assistant user. Nobody else in the household, administrators included, is shown the questions or answers through Home Assistant.
- Answers are stored unencrypted in Home Assistant's own storage (`.storage/twofold`). Anyone who can read the files on the Home Assistant machine, or a backup of it, can read them.
- Added questions carry no author. With only two of you, a question you did not write and that is not in the built-in library was written by your partner. The library is public, so this is unlisted rather than secret.
- Removing the integration deletes all stored questions and answers.

## Automations

Twofold fires the event `twofold_revealed` (with the day) when both answers are in.

The action `twofold.send_test` sends one partner the current question's notification, exactly as the daily one arrives, so you can see it on your phone without notifying anyone else.

The first question appears as soon as Twofold is set up, without a notification. Notifications start with the next daily question.

## Development

```
pytest tests
```

The tests cover the question picking, the reveal rule and the streak. They load `engine.py` and `questions.py` directly, so they do not need Home Assistant installed.
