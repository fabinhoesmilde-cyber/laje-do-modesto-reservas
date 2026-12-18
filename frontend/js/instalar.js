// Mostra primeiro os passos do aparelho da pessoa.
(function () {
  if (window.lajeApp && window.lajeApp.jaInstalado()) {
    document.getElementById("instalarPronto").hidden = false;
  }
  if (window.lajeApp && !window.lajeApp.ehIphone()) {
    var android = document.getElementById("passosAndroid");
    android.parentNode.insertBefore(android, document.getElementById("passosIphone"));
  }
})();
