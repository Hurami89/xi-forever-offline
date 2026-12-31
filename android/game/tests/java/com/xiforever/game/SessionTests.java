package com.xiforever.game;

import android.app.Activity;
import android.app.Notification;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.SystemClock;

import com.rubymatrix.xionanything.GameActivity;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.file.Files;
import java.util.concurrent.TimeUnit;

public final class SessionTests {
    private static int checks;

    private static void check(boolean ok, String what) {
        checks++;
        if (!ok)
            throw new AssertionError(what);
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 2) {
            Activity.filesRoot = new File(args[0]);
            Intent launch = new Intent().putExtra(GameSession.TOKEN, args[1]);
            check(GameSession.claim(new Activity(), launch) != null, "child claimed the launch");
            System.out.println("claimed");
            System.in.read();
            return;
        }
        Activity.filesRoot = new File(args[0], "session-tests");
        Files.createDirectory(Activity.filesRoot.toPath());
        Activity launcher = new Activity();
        reservations(launcher);
        service(launcher);
        System.out.println("game session and foreground service: " + checks + " checks pass");
    }

    private static void reservations(Activity app) throws Exception {
        File record = new File(Activity.filesRoot, "game-session.v1");
        GameSession pending = GameSession.reserve(app, GameSession.World.HUB);
        Intent first = pending.identify(new Intent());
        SystemClock.adjustment = -10_000;
        check(GameSession.claim(app, first) == null && !record.exists(), "a negative uptime age releases the reservation");
        SystemClock.adjustment = 0;
        pending = GameSession.reserve(app, GameSession.World.HUB);
        SystemClock.adjustment = 61_000;
        check(!pending.canLaunch(app), "a reservation expires");
        SystemClock.adjustment = 0;
        GameSession next = GameSession.reserve(app, GameSession.World.OTHER);
        pending.abandonLaunch(app);
        check(next.canLaunch(app), "an old cancellation cannot discard a newer reservation");
        next.abandonLaunch(app);
        check(GameSession.current(app) == null, "abandoned reservation can be retried");
        Files.write(record.toPath(), new byte[] {0, 8, 1});
        next = GameSession.reserve(app, GameSession.World.PHONE);
        check(next != null, "a truncated record with no owner is replaced");

        // Use a second JVM to exercise the actual kernel lock, including its release on process death.
        Intent intent = next.identify(new Intent());
        File javaBin = new File(System.getProperty("java.home"), "bin/java");
        java.lang.Process child = new ProcessBuilder(javaBin.getPath(), "-ea", "-cp",
                System.getProperty("java.class.path"), SessionTests.class.getName(), Activity.filesRoot.getPath(),
                intent.getStringExtra(GameSession.TOKEN)).redirectError(java.lang.ProcessBuilder.Redirect.INHERIT).start();
        try {
            BufferedReader result = new BufferedReader(new InputStreamReader(child.getInputStream(), "UTF-8"));
            check("claimed".equals(result.readLine()), "child owns the game lock");
            check(next.isCurrentGame(app), "the launcher reads the live session without Android's process list");
            Files.write(record.toPath(), new byte[] {0, 11, 2});
            try {
                GameSession.reserve(app, GameSession.World.HUB);
                throw new AssertionError("corrupt record admitted a second game");
            } catch (IOException expected) {
                check(record.isFile(), "damaged record is retained while a client holds the lock");
            }
            check(GameSession.blockNewGame(app) && app.started.isEmpty(), "invalid live record cannot start or return");
        } finally {
            child.destroyForcibly();
            check(child.waitFor(10, TimeUnit.SECONDS), "child process terminated");
        }
        check(GameSession.current(app) == null && !record.exists(), "kernel releases ownership after process death");
        check(record.mkdir(), "create an unreadable record fixture");
        try {
            GameSession.reserve(app, GameSession.World.PHONE);
            throw new AssertionError("I/O failure was treated as a discarded record");
        } catch (IOException expected) {
            check(record.isDirectory(), "I/O failure leaves the record untouched");
        }
        check(record.delete(), "remove the disposable fixture");
    }

    private static void service(Activity app) throws Exception {
        GameSession.World.HUB.setBackground(app, true);
        GameSession launch = GameSession.reserve(app, GameSession.World.HUB);
        GameActivity game = new GameActivity();
        game.setIntent(launch.identify(new Intent(game, GameActivity.class)));
        check(ClientForegroundService.attach(game), "valid activity owns the session");
        ClientForegroundService.promote(game);
        check(game.servicesStarted.size() == 1 && !game.backgroundGameplay, "wait for foreground promotion");
        ClientForegroundService service = new ClientForegroundService();
        Build.VERSION.SDK_INT = 34;
        check(service.onStartCommand(game.servicesStarted.get(0), 0, 1) == Service.START_NOT_STICKY,
                "the real service will not restart after process death");
        Notification notification = service.foreground;
        check(notification.ongoing && "Gameplay active \u00B7 The Hub".contentEquals(notification.text),
                "notification has the expected text and ongoing flag");
        check(service.foregroundType == ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE && game.backgroundGameplay,
                "Android 14 foreground type and approved execution");
        check("Return to Game".contentEquals(notification.actions.get(0).label)
                && launch.matches(notification.content.intent)
                && GameSession.RETURN.equals(notification.content.intent.getAction()), "Return identifies this game");
        Intent exit = notification.actions.get(1).intent.intent;
        check("Exit Game".contentEquals(notification.actions.get(1).label) && launch.matches(exit),
                "Exit identifies this game");

        GameActivity duplicate = new GameActivity();
        duplicate.setIntent(game.getIntent());
        check(!ClientForegroundService.attach(duplicate) && duplicate.finished && duplicate.taskRemovals == 0,
                "reject a duplicate instance without removing the valid game's task");
        ClientForegroundService.detach(duplicate);
        check(duplicate.started.isEmpty() && game.servicesStopped.isEmpty() && game.backgroundGameplay,
                "a rejected duplicate leaves the game and service untouched");

        service.onStartCommand(new Intent().setAction(exit.getAction()), 0, 2);
        service.onTaskRemoved(new Intent(game, GameActivity.class));
        check(!game.finished && service.foreground == notification && service.stops == 0,
                "stale commands and task intents cannot affect the live game");
        service.onDestroy();
        check(!game.backgroundGameplay, "unexpected service removal returns the game to normal SDL lifecycle");
        service = new ClientForegroundService();
        service.onStartCommand(game.servicesStarted.get(0), 0, 1);
        notification = service.foreground;
        service.onStartCommand(exit, 0, 3);
        service.onStartCommand(exit, 0, 4);
        check(game.taskRemovals == 1 && service.foreground == notification && service.stops == 0,
                "repeated Exit requests finish once and retain foreground coverage");
        check(GameSession.reserve(app, GameSession.World.PHONE) == null,
                "native teardown still owns the game lock");
        ClientForegroundService.detach(game);
        check(game.servicesStopped.size() == 1, "activity requests service stop after native teardown");
        service.onDestroy();
        check(service.foreground == null, "service removal clears the notification");
        Handed.gameDied();
        check(!ClientForegroundService.requestExit(app, launch) && app.servicesStarted.isEmpty(), "stale Hub Exit is ignored");

        GameActivity cold = new GameActivity();
        cold.setIntent(launch.returnIntent(cold));
        check(!ClientForegroundService.attach(cold) && cold.finished
                && cold.started.get(0).getBooleanExtra(GameSession.CLOSED, false), "cold Return recovers to Hub");
        GameActivity stale = new GameActivity();
        stale.setIntent(game.getIntent());
        check(!ClientForegroundService.attach(stale) && stale.finished, "old Recents intent cannot replay login");

        GameSession other = GameSession.reserve(app, GameSession.World.OTHER);
        GameActivity normal = new GameActivity();
        normal.setIntent(other.identify(new Intent(normal, GameActivity.class)));
        check(ClientForegroundService.attach(normal), "a fresh session can start");
        ClientForegroundService.promote(normal);
        check(normal.servicesStarted.isEmpty() && !normal.backgroundGameplay, "Off does not request a foreground service");
        check(ClientForegroundService.requestExit(app, other), "the Hub can exit a default-off game");
        ClientForegroundService second = new ClientForegroundService();
        second.onTaskRemoved(normal.getIntent());
        second.onStartCommand(app.servicesStarted.get(0), 0, 1);
        check(normal.taskRemovals == 1 && second.stops == 0, "Recents and Hub Exit share the deferred stop");
        ClientForegroundService.detach(normal);
        Handed.gameDied();
    }
}
