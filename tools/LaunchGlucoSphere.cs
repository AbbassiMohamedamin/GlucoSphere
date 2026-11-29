using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Threading;
using System.Threading.Tasks;

internal static class LaunchGlucoSphere
{
    private static int Main(string[] args)
    {
        bool noBrowser = args.Length == 1 && args[0] == "--no-browser";
        if (args.Length != 0 && !noBrowser)
        {
            Console.Error.WriteLine("Usage: GlucoSphere.exe [--no-browser]");
            return 2;
        }

        try
        {
            Directory.SetCurrentDirectory(AppDomain.CurrentDomain.BaseDirectory);
            if (!File.Exists("docker-compose.yml"))
                throw new InvalidOperationException("Keep GlucoSphere.exe in the project folder beside docker-compose.yml.");

            string desktop = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),
                @"Docker\Docker\Docker Desktop.exe");
            string bundledDocker = Path.Combine(Path.GetDirectoryName(desktop), @"resources\bin\docker.exe");
            string docker = File.Exists(bundledDocker) ? bundledDocker : "docker.exe";
            try
            {
                Run(docker, "--version", true);
            }
            catch (System.ComponentModel.Win32Exception)
            {
                throw new InvalidOperationException("Docker was not found. Install Docker Desktop, then run GlucoSphere.exe again.");
            }

            EnsureDocker(docker, desktop);
            if (!File.Exists(".env"))
                File.Copy(".env.example", ".env");

            Console.WriteLine("Building and starting PostgreSQL, Neo4j, the API, and the web app...");
            Run(docker, "compose up -d --build --wait --wait-timeout 300", false);
            string api = ServiceUrl(docker, "api", 8000);
            string web = ServiceUrl(docker, "web", 80);
            CheckHttp(api + "/health");
            CheckHttp(web + "/");
            Console.WriteLine("Web app: " + web);
            Console.WriteLine("API docs: " + api + "/docs");

            if (!noBrowser)
            {
                try { Process.Start(web); }
                catch (System.ComponentModel.Win32Exception)
                {
                    Console.WriteLine("Open the web app using the address above.");
                    Pause();
                }
            }
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine("Startup failed. " + error.Message);
            if (!noBrowser)
                Pause();
            return 1;
        }
    }

    private static void Pause()
    {
        Console.WriteLine("Press Enter to close.");
        Console.ReadLine();
    }

    private static void EnsureDocker(string docker, string desktop)
    {
        if (DockerReady(docker))
            return;

        if (File.Exists(desktop))
            Process.Start(new ProcessStartInfo(desktop) { WindowStyle = ProcessWindowStyle.Hidden });

        Console.WriteLine("Waiting for the Docker engine...");
        Stopwatch timer = Stopwatch.StartNew();
        while (timer.Elapsed < TimeSpan.FromMinutes(2))
        {
            Thread.Sleep(3000);
            if (DockerReady(docker))
                return;
        }
        throw new InvalidOperationException("The Docker engine did not become ready. Check Docker Desktop and try again.");
    }

    private static bool DockerReady(string docker)
    {
        try
        {
            Run(docker, "info --format \"{{.ServerVersion}}\"", true);
            return true;
        }
        catch (InvalidOperationException)
        {
            return false;
        }
    }

    private static string Run(string executable, string arguments, bool capture)
    {
        var options = new ProcessStartInfo(executable, arguments)
        {
            UseShellExecute = false,
            RedirectStandardOutput = capture,
            RedirectStandardError = capture
        };
        using (Process process = Process.Start(options))
        {
            Task<string> output = capture ? process.StandardOutput.ReadToEndAsync() : null;
            Task<string> errors = capture ? process.StandardError.ReadToEndAsync() : null;
            if (!process.WaitForExit(capture ? 10000 : -1))
            {
                process.Kill();
                throw new InvalidOperationException("Docker " + arguments + " timed out.");
            }
            if (process.ExitCode != 0)
            {
                string detail = capture ? " " + errors.Result.Trim() : " See the Docker output above.";
                throw new InvalidOperationException("Docker " + arguments + " exited with code " + process.ExitCode + "." + detail);
            }
            return capture ? output.Result.Trim() : "";
        }
    }

    private static string ServiceUrl(string docker, string service, int containerPort)
    {
        string binding = Run(docker, "compose port " + service + " " + containerPort, true);
        string first = binding.Split('\n')[0].Trim();
        int port;
        if (!int.TryParse(first.Substring(first.LastIndexOf(':') + 1), out port) || port < 1 || port > 65535)
            throw new InvalidOperationException("Docker Compose did not publish a valid port for " + service + ".");
        return "http://localhost:" + port;
    }

    private static void CheckHttp(string url)
    {
        var localAddress = new UriBuilder(url) { Host = "127.0.0.1" };
        var request = WebRequest.CreateHttp(localAddress.Uri);
        request.Proxy = null;
        request.Timeout = 15000;
        try
        {
            using (var response = (HttpWebResponse)request.GetResponse())
                Console.WriteLine("HTTP " + (int)response.StatusCode + " " + url);
        }
        catch (WebException error)
        {
            throw new InvalidOperationException("Could not verify " + url + ". " + error.Message, error);
        }
    }
}
