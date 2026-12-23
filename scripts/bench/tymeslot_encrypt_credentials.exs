[user, password] =
  case {System.get_env("TC_USER"), System.get_env("TC_PASS")} do
    {u, p} when is_binary(u) and is_binary(p) ->
      [u, p]

    _ ->
      [u, p | _] = String.split(File.read!("/app/data/tc_creds.txt"), "\n")
      [u, p]
  end

IO.puts(Base.encode64(Tymeslot.Security.Encryption.encrypt(user)))
IO.puts(Base.encode64(Tymeslot.Security.Encryption.encrypt(password)))
