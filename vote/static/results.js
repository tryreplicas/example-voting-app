// Keeps the Results Board on the vote page up to date.
(function () {
  var POLL_MS = 2000;
  var status = document.getElementById('results-status');

  function show(tally) {
    var total = tally.a + tally.b;
    // Round one side and derive the other, so the two always add up to 100%.
    var aPercent = total ? Math.round(tally.a / total * 100) : 0;
    var percents = { a: aPercent, b: total ? 100 - aPercent : 0 };

    document.querySelectorAll('#results-board .result').forEach(function (row) {
      var option = row.dataset.option;
      var votes = tally[option];
      row.querySelector('dd').textContent =
        percents[option] + '% (' + votes + (votes === 1 ? ' vote)' : ' votes)');
      row.querySelector('.bar').style.width = percents[option] + '%';
    });
    status.textContent = total
      ? total + (total === 1 ? ' vote' : ' votes') + ' so far'
      : 'No votes yet';
  }

  function refresh() {
    // Don't poll from background tabs.
    if (document.hidden) {
      setTimeout(refresh, POLL_MS);
      return;
    }
    fetch('/results')
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(show)
      .catch(function () {
        status.textContent = 'Live results are unavailable right now';
      })
      .then(function () { setTimeout(refresh, POLL_MS); });
  }

  refresh();
})();
