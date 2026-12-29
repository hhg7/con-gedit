#!/usr/bin/env perl
# Tests of plugins/codecompletion/perl-server.pl of gedit, on the modules in perl/lib.
# usage: perl perl-server.t [<perl-server.pl>]; the default is the one that is installed
use strict;
use warnings;
use utf8;
use Encode qw(decode encode);
use File::Basename qw(dirname);
use File::Spec;
use IPC::Open2;
use JSON::PP;
use Test::More;

my ($server) = @ARGV ? @ARGV : glob '/usr/lib/*/gedit/plugins/codecompletion/perl-server.pl';
-f ($server || '') or BAIL_OUT('no server at ' . ($server || '/usr/lib'));
my $here = File::Spec->rel2abs(dirname(__FILE__)) . '/perl';
binmode Test::More->builder->$_, ':encoding(UTF-8)' for qw(output failure_output);
$SIG{ALRM} = sub { BAIL_OUT('no answer from the server') };
alarm 50; # s; all of it takes less than 1
my $pid = open2(my $out, my $in, $^X, $server);
my $json = JSON::PP->new->utf8;
my $last_id = 0;

sub notify {
	my ($method, $params, @id) = @_;
	my $body = $json->encode({jsonrpc => '2.0', method => $method, params => $params, @id});
	print $in 'Content-Length: ', length $body, "\r\n\r\n", $body;
	$in->flush;
}

sub request {
	notify(@_, id => ++$last_id);
	my $length;
	while (defined(my $line = <$out>)) {
		last if $line eq "\r\n";
		($length) = $line =~ /(\d+)/;
	}
	read $out, (my $body), $length;
	return $json->decode($body)->{result};
}

# opens $code as a document, and asks about the place of the "|" in it
sub ask {
	my ($method, $code) = @_;
	$code = "use lib 'lib';\n$code";
	my $before = (split /\|/, $code, 2)[0];
	$code =~ s/\|//;
	my $uri = "file://$here/a%20b.pl";
	notify('textDocument/didOpen', {textDocument => {uri => $uri, text => $code}});
	my ($last) = $before =~ /([^\n]*)\z/;
	return request("textDocument/$method", {textDocument => {uri => $uri},
		position => {line => $before =~ tr/\n//, character => length(encode('UTF-16LE', $last)) / 2}});
}

sub names { return [map { $_->{label} } @{ ask('completion', $_[0]) }] }
sub names_like { my ($code, $pattern) = @_; return [grep { /$pattern/ } @{ names($code) }] }

sub details {
	my ($code, $name) = @_;
	my ($item) = grep { $_->{label} eq $name } @{ ask('completion', $code) };
	my $full = request('completionItem/resolve', $item);
	return [$full->{detail}, $full->{documentation}];
}

sub hover {
	my $found = ask('hover', $_[0]) or return undef;
	my $range = $found->{range};
	return [$found->{contents}[0]{value}, $range->{start}{character}, $range->{end}{character}];
}

ok(request('initialize', {})->{capabilities}{hoverProvider}, 'initialize');

# modules
is_deeply(names('use Zoo::|'), ['Night', 'Tools'], 'modules in a folder');
is_deeply(names_like('use Zo|', qr/^Zoo/), ['Zoo::Night', 'Zoo::Tools'], 'modules of "use lib"');
is_deeply(names_like('use |', qr/^(?:List::Util|strict)\z/), ['List::Util', 'strict'], 'modules of @INC');
my $module = details('use |', 'Zoo::Tools');
is($module->[0], 'package Zoo::Tools 1.02;', 'the version');
like($module->[1], qr/^NAME\n  Zoo::Tools - Tools for a zoo with é and 😀\n\nFUNCTIONS\n/, 'the documentation of a module');
is(details('use |', 'Zoo::Night')->[1], 'This module has no documentation.', 'a module without documentation');

# what is imported
my $mine = qr/lion|cage|bear|quiet|private|commented/;
is_deeply(names_like("use Zoo::Tools;\n|", $mine), ['feed_lions'], '@EXPORT');
is_deeply(names_like("use Zoo::Tools 1.01;\n|", $mine), ['feed_lions'], '@EXPORT, with a version');
is_deeply(names_like("use Zoo::Tools ();\n|", $mine), [], 'nothing');
is_deeply(names_like("use Zoo::Tools qw(count_cages\n\twash_bears no_such_thing);\n|", $mine), ['count_cages', 'wash_bears'], 'a list');
is_deeply(names_like("use Zoo::Tools ':all';\n|", $mine), ['count_cages', 'feed_lions', 'quietly', 'wash_bears'], ':all');
is_deeply(names_like("use Zoo::Tools ':water';\n|", $mine), ['wash_bears'], 'a tag');
is_deeply(names_like("# use Zoo::Tools;\n\n=pod\n\nuse Zoo::Tools;\n\n=cut\n\n|\n__END__\nuse Zoo::Tools;\n", $mine), [], 'not in comments, POD and after __END__');
is_deeply(names_like("|\nuse Zoo::Tools;\n", $mine), ['feed_lions'], 'a module that is used further down');
is_deeply(names("use Zoo::Tools qw(|"), ['count_cages', 'feed_lions', 'quietly', 'wash_bears'], 'the list of an import');
is_deeply(names("use Zoo::Tools;\n\$|"), [], 'variables');

# functions and methods
is_deeply(names('Zoo::Tools::|'), ['count_cages', 'feed_lions', 'new', 'quietly', 'wash_bears'], 'functions of a package');
is_deeply(names('Zoo::Tools->|'), ['close_gate', 'new', 'open_gate'], 'methods of a class');
is_deeply(names('Zoo::Night->|'), ['close_gate', 'lock_up', 'new', 'open_gate'], 'inherited methods');
is_deeply(names("my \$z = Zoo::Night->new(1);\n'😀'; \$z->|\n\$z = List::Util->new;"), ['close_gate', 'lock_up', 'new', 'open_gate'], 'methods of an object');
is_deeply(names('$row->|'), [], 'an unknown object');

# documentation
my $use = "use Zoo::Tools ':all';\n";
is_deeply(details("$use|", 'feed_lions'), ['Zoo::Tools::feed_lions', <<'END' =~ s/\n\z//r], 'a function, with a table');
  Feeds them.

   feed_lions(kg => 5);

    Option  Description
    ------  ------------
    kg      Meat & bones

 Notes
  They bite.

  *   `count_cages`: an option, which is not the function
END
is(details("$use|", 'count_cages')->[1], " count_cages(\$zoo, \@names)\n count_all_cages(\$zoo)\n  Counts cages. See also `quietly`.", 'headings that share a text');
like(details("$use|", 'quietly')->[1], qr/^Zoo::Tools mentions quietly under `count_all_cages\(\$zoo\)`:/, 'a function without a section');
is(details("$use|", 'wash_bears')->[1], 'Zoo::Tools does not describe wash_bears.', 'a function without documentation');
like(details('Zoo::Night->|', 'open_gate')->[1], qr/^\s*\$zoo->open_gate\(\*?\$n\*?\)\n\s*Opens a gate\.\z/, 'an item');

# the word under the pointer
is_deeply(hover("${use}'é😀', feed|_lions(1)"), ['Zoo::Tools::feed_lions', 7, 17], 'a function');
is_deeply(hover('use Zoo::To|ols;'), ['package Zoo::Tools 1.02;', 4, 14], 'a module');
is_deeply(hover('use Zoo::Tools qw(wash|_bears);'), ['Zoo::Tools::wash_bears', 18, 28], 'an imported name');
is_deeply(hover('Zoo::Tools::feed|_lions()'), ['Zoo::Tools::feed_lions', 0, 22], 'a full name');
is_deeply(hover('Zoo::Night->open|_gate'), ['Zoo::Tools::open_gate', 12, 21], 'an inherited method');
is(hover("$use$_"), undef, "nothing at $_") for '$feed|_lions', '$h{feed|_lions}', 'feed|_lions => 1', '$row->feed|_lions', 'sub feed|_lions', 'fore|ach';
is_deeply(hover("${use}map {feed|_lions(\$_)} 1"), ['Zoo::Tools::feed_lions', 5, 15], 'a call in a block');

close $in;
waitpid $pid, 0;
is($?, 0, 'the server ends with its input');
done_testing();
