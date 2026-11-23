def test_main_runs(monkeypatch, capsys):
    import src.main as main_module

    # Don't hit the network or the real database in a smoke test.
    monkeypatch.setattr(main_module, "collect", lambda: {"Fake source": 3})
    main_module.main()
    assert "Fake source: 3 new articles" in capsys.readouterr().out
