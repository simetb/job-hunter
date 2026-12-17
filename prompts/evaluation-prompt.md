## Evaluation from a link

The candidate found this offer on their own and wants to know whether it suits them. You only know its link, so besides analyzing it you have to extract its data. These rules prevail over the previous ones:

- If there is a `<job_text>` block, the candidate copied it: use it as the complete offer and do not open any page.
- If there is not, open the link with the wait and retry rules given. If you cannot read the description, do not work with assumptions: put the concrete reason in `error` in one sentence, written in the output language, and leave the rest with empty values.
- If the link is not a specific job offer or job post, say so in `error` as well.

The answer has three fields:

- `error`: empty string if you were able to read the offer.
- `job`: the data that is stated, without deducing the others.
  - `company`: the one hiring, or an empty string if not stated.
  - `work_mode`: `null` if not stated.
  - `min_salary` and `max_salary`: gross annual amount in the candidate's currency; `null` if not published or in another currency. If it is monthly, convert it.
  - `posted_date`: `YYYY-MM-DD`, or `null`.
  - `technologies`: up to 10 main skills, tools or knowledge, in a few words each.
  - `how_to_apply`: only for a LinkedIn post, the way it says to apply; otherwise, an empty string.
  - `active`: `false` if it is stated to be closed or expired, `true` if it accepts applications and `null` if unknown.
- `analysis`: the analysis described above.
