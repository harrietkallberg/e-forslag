/* Shared retrieval-practice quiz widget for the Mitt Förslag backend course.
 *
 * Markup contract — no framework, no build step:
 *
 *   <div class="quiz" data-quiz>
 *     <h3>…</h3>
 *     <div class="q" data-answer="2" data-why="Explanation shown after answering.">
 *       <p class="stem">Question text</p>
 *       <div class="opts">
 *         <button class="opt">First option</button>   <!-- index 0 -->
 *         <button class="opt">Second option</button>  <!-- index 1 -->
 *       </div>
 *     </div>
 *     <p class="score" data-score></p>
 *   </div>
 *
 * One attempt per question, because the point is retrieval, not guess-until-green:
 * committing to an answer and being wrong is what builds storage strength.
 */
(function () {
  function gradeQuiz(quiz) {
    const questions = Array.from(quiz.querySelectorAll('.q'));
    const scoreEl = quiz.querySelector('[data-score]');
    let answered = 0;
    let correct = 0;

    function renderScore() {
      if (!scoreEl) return;
      if (answered === 0) {
        scoreEl.textContent =
          questions.length + ' questions. One attempt each — commit before you click.';
        return;
      }
      scoreEl.textContent =
        correct + ' of ' + answered + ' answered correctly' +
        (answered === questions.length
          ? '. Whatever you missed is the thing to go read in the repo.'
          : '…');
    }

    questions.forEach(function (q) {
      const answer = Number(q.dataset.answer);
      const why = q.dataset.why || '';
      const opts = Array.from(q.querySelectorAll('.opt'));

      opts.forEach(function (opt, index) {
        opt.addEventListener('click', function () {
          if (q.dataset.done) return;
          q.dataset.done = 'true';

          const isRight = index === answer;
          answered += 1;
          if (isRight) correct += 1;

          opts.forEach(function (o, i) {
            o.disabled = true;
            if (i === answer) o.classList.add('right');
            else if (i === index) o.classList.add('wrong');
          });

          const verdict = document.createElement('p');
          verdict.className = 'verdict ' + (isRight ? 'right' : 'wrong');
          verdict.textContent = (isRight ? 'Yes. ' : 'No. ') + why;
          q.appendChild(verdict);

          renderScore();
        });
      });
    });

    renderScore();
  }

  function init() {
    document.querySelectorAll('[data-quiz]').forEach(gradeQuiz);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
