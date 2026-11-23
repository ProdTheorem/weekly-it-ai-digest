def test_main_runs(monkeypatch, capsys):
    import src.main as main_module

    # Don't hit the network or the real database in a smoke test.
    monkeypatch.setattr(main_module, "collect", lambda: {"Fake source": 3})
    monkeypatch.setattr(
        main_module, "fetch_texts", lambda: {"ok": 2, "blocked": 1, "failed": 0}
    )
    main_module.main()
    out = capsys.readouterr().out
    assert "Fake source: 3 new articles" in out
    assert "Article text: 2 fetched, 1 blocked, 0 failed" in out
