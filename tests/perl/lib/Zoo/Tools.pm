package Zoo::Tools;
# A module for the tests of code completion. It is read, not run.
use strict;
use Exporter 'import';
our $VERSION = '1.02';
our @EXPORT = qw(feed_lions);
our @EXPORT_OK = (@EXPORT, qw(count_cages &wash_bears quietly), '$variable'); # push @EXPORT_OK, 'commented_out';
our %EXPORT_TAGS = (all => \@EXPORT_OK, water => ['wash_bears']);

sub new { }
sub feed_lions { }
sub _private { }

1;
__END__

=encoding utf8

=head1 NAME

Zoo::Tools - Tools for a zoo with é and 😀

=head1 FUNCTIONS

=head2 C<feed_lions>

Feeds them.

 feed_lions(kg => 5);

=begin html

<table><thead><tr><th>Option</th><th>Description</th></tr></thead>
<tbody><tr><td><code>kg</code></td><td>Meat &amp; bones</td></tr></tbody></table>

=end html

=head3 Notes

They bite.

=over

=item * C<count_cages>: an option, which is not the function

=back

=head2 count_cages($zoo, @names)

=head2 count_all_cages($zoo)

Counts cages. See also C<quietly>.

=head1 METHODS

=over

=item $zoo->open_gate(I<$n>)

Opens a gate.

=item $zoo->close_gate

Closes it.

=back

=cut
